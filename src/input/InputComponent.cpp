#include <QDebug>
#include <QRegularExpression>  // ICEFIN-HOOK: filter for the connect page
#include "InputComponent.h"
#include "icefin/audio/AudioState.h"  // ICEFIN-HOOK: receiver volume over CEC during passthrough (PLAN 3.7)
#ifdef ICEFIN_SDL3  // ICEFIN-HOOK: SDL3 gamepad layer (PLAN 7.1)
#include "icefin/input/GamepadService.h"  // ICEFIN-HOOK: SDL3 gamepad layer (PLAN 7.1)
#endif  // ICEFIN-HOOK: SDL3 gamepad layer
#include "settings/SettingsComponent.h"
#include "system/SystemComponent.h"
#include "power/PowerComponent.h"
#include "InputKeyboard.h"
#include "InputSocket.h"

#ifdef Q_OS_MAC
#include "apple/InputAppleRemote.h"
#include "apple/InputAppleMediaKeys.h"
#endif

#ifdef HAVE_SDL
#include "InputSDL.h"
#endif

#ifdef HAVE_LIRC
#include "InputLIRC.h"
#endif

#ifdef HAVE_CEC
#include "InputCEC.h"
#endif

#define LONG_HOLD_MSEC 500
#define INITAL_AUTOREPEAT_MSEC 650

// Synthetic key repeat events are emitted at 60ms intervals. The interval is
// half of the fastest press-and-release time. Empirical key repeat intervals:
//   * Key hold on macOS wireless USB keyboard with fastest key repeat preference: ~35s
//   * Press and release on macOS wireless USB keyboard (like a meth monkey): ~120ms
//   * Key hold on macOS Apple TV IR remote + FLiRC (3.8 firmware) with fastest key repeat preference: ~35s
//   * Press and release on macOS Apple TV IR remote + FLiRC (3.8 firmware): ~150ms
//
#define AUTOREPEAT_MSEC 60

///////////////////////////////////////////////////////////////////////////////////////////////////
InputComponent::InputComponent(QObject* parent) : ComponentBase(parent)
{
  m_mappings = new InputMapping(this);
}

///////////////////////////////////////////////////////////////////////////////////////////////////
bool InputComponent::addInput(InputBase* base)
{
  if (!base->initInput())
  {
    qWarning() << "Failed to init input:" << base->inputName();
    return false;
  }

  qInfo() << "Successfully inited input:" << base->inputName();
  m_inputs.push_back(base);

  // we connect to the provider receivedInput signal, then we check if the name
  // needs to be remaped in remapInput and then finally send it out to JS land.
  //
  connect(base, &InputBase::receivedInput, this, &InputComponent::remapInput);

  // for auto-repeating inputs
  //
  m_autoRepeatTimer = new QTimer(this);
  connect(m_autoRepeatTimer, &QTimer::timeout, [=]()
  {
    if (!m_autoRepeatActions.isEmpty())
    {
      qDebug() << "Emit input action (autorepeat):" << m_autoRepeatActions;
      const QStringList actions = Icefin::Audio::state().routeVolumeActions(m_autoRepeatActions);  // ICEFIN-HOOK: CEC volume (PLAN 3.7)
      if (!actions.isEmpty()) emit hostInput(actions);  // ICEFIN-HOOK: CEC volume (PLAN 3.7)
    }

    m_autoRepeatTimer->setInterval(AUTOREPEAT_MSEC);
  });

  return true;
}

///////////////////////////////////////////////////////////////////////////////////////////////////
bool InputComponent::componentInitialize()
{
  // load our input mappings
  m_mappings->loadMappings();

  addInput(&InputKeyboard::Get());
  addInput(new InputSocket(this));

#ifdef Q_OS_MAC
  addInput(new InputAppleRemote(this));
  addInput(new InputAppleMediaKeys(this));
#endif
#ifdef HAVE_SDL
  if (SettingsComponent::Get().value(SETTINGS_SECTION_MAIN, "sdlEnabled").toBool())
    addInput(new InputSDL(this));
#endif
#ifdef ICEFIN_SDL3  // ICEFIN-HOOK: SDL3 gamepad layer replaces InputSDL (PLAN 7.1)
  if (SettingsComponent::Get().value(SETTINGS_SECTION_MAIN, "sdlEnabled").toBool())  // ICEFIN-HOOK: same switch as upstream
    addInput(new Icefin::Input::GamepadService(this));  // ICEFIN-HOOK: SDL3 gamepad layer
#endif  // ICEFIN-HOOK: SDL3 gamepad layer
#ifdef HAVE_LIRC
  addInput(new InputLIRC(this));
#endif
#ifdef HAVE_CEC
  if (SettingsComponent::Get().value(SETTINGS_SECTION_CEC, "enable").toBool())
    addInput(new InputCEC(this));
#endif

  return true;
}

/////////////////////////////////////////////////////////////////////////////////////////
void InputComponent::handleAction(const QString& action)
{
  if (action.startsWith("host:"))
  {
    QStringList argList = action.mid(5).split(" ");
    QString hostCommand = argList.value(0);
    QString hostArguments;

    if (argList.size() > 1)
    {
      argList.pop_front();
      hostArguments = argList.join(" ");
    }

    qDebug() << "Got host command:" << hostCommand << "arguments:" << hostArguments;
    if (m_hostCommands.contains(hostCommand))
    {
      ReceiverSlot* recvSlot = m_hostCommands.value(hostCommand);
      if (recvSlot)
      {
        if (recvSlot->m_function)
        {
          qDebug() << "Invoking anonymous function";
          recvSlot->m_function();
        }
        else
        {
          qDebug() << "Invoking slot" << qPrintable(recvSlot->m_slot.data());

          bool success;
          if (recvSlot->m_hasArguments)
          {
            success = QMetaObject::invokeMethod(recvSlot->m_receiver, recvSlot->m_slot.data(),
                                                Qt::AutoConnection, Q_ARG(const QString&, hostArguments));
          }
          else
          {
            success = QMetaObject::invokeMethod(recvSlot->m_receiver, recvSlot->m_slot.data(),
                                                Qt::AutoConnection);
          }

          if (!success)
          {
            qCritical() << "Invoking slot" << qPrintable(recvSlot->m_slot.data()) << "failed!";
          }
        }
      }
    }
    else
    {
      qWarning() << "No such host command:" << hostCommand;
    }
  }
}

///////////////////////////////////////////////////////////////////////////////////////////////////
void InputComponent::remapInput(const QString &source, const QString &keycode, InputBase::InputkeyState keyState)
{
  qDebug() << "Input received: source:" << source << "keycode:" << keycode << ":" << keyState;

  emit receivedInput();

  if (keyState == InputBase::KeyUp)
  {
    cancelAutoRepeat();

    if (!m_currentLongPressAction.isEmpty())
    {
      QString type;
      if (m_longHoldTimer.elapsed() > LONG_HOLD_MSEC)
        type = "long";
      else
        type = "short";

      QString action = m_currentLongPressAction.value(type).toString();

      m_currentLongPressAction.clear();

      qDebug() << "Emit input action (" + type + "):" << action;
      emit hostInput(QStringList{action});
    }

    return;
  }

  QStringList queuedActions;
  m_autoRepeatActions.clear();

  auto actions = m_mappings->mapToAction(source, keycode);
  for (const auto& action : actions)
  {
    if (action.typeId() == QMetaType::QString)
    {
      queuedActions.append(action.toString());
      m_autoRepeatActions.append(action.toString());
    }
    else if (action.typeId() == QMetaType::QVariantMap)
    {
      QVariantMap map = action.toMap();
      if (map.contains("long"))
      {
        // Don't overwrite long actions if there was no key up event yet.
        // (It could be a key autorepeated by Qt.)
        if (m_currentLongPressAction.isEmpty())
        {
          m_longHoldTimer.start();
          m_currentLongPressAction = map;
        }
      }
      else if (map.contains("short"))
      {
        queuedActions.append(map.value("short").toString());
      }
    }
    else if (action.typeId() == QMetaType::QStringList)
    {
      queuedActions.append(action.toStringList());
    }
  }

  if (!m_autoRepeatActions.isEmpty() && keyState != InputBase::KeyPressed
      && SettingsComponent::Get().value(SETTINGS_SECTION_MAIN, "enableInputRepeat").toBool())
    m_autoRepeatTimer->start(INITAL_AUTOREPEAT_MSEC);

  queuedActions = Icefin::Audio::state().routeVolumeActions(queuedActions);  // ICEFIN-HOOK: CEC volume during passthrough (PLAN 3.7)
  if (!queuedActions.isEmpty())
  {
    if (SystemComponent::Get().isWebClientConnected())
    {
      qDebug() << "Emit input action:" << queuedActions;
      emit hostInput(queuedActions);
    }
    else
    {
      qDebug() << "Web Client has not connected, handling input in host instead.";
      executeActions(queuedActions);
      // ICEFIN-HOOK: the connect page works with a remote too (connectRemote.js, PLAN 11.12). No web client has said hello
      // yet, so only a page that connected to hostInput itself hears this. The first press goes without host: actions (carried out just above);
      // ICEFIN-HOOK: a held button's repeats go unfiltered, and connectRemote.js ignores all but the arrows, OK and Back.
      const QStringList forPage = queuedActions.filter(QRegularExpression("^(?!host:)"));  // ICEFIN-HOOK: see above
      if (!forPage.isEmpty()) emit hostInput(forPage);  // ICEFIN-HOOK: see above
    }
  }
}

/////////////////////////////////////////////////////////////////////////////////////////
void InputComponent::executeActions(const QStringList& actions)
{
  for (auto action : actions)
    handleAction(action);
}

/////////////////////////////////////////////////////////////////////////////////////////
void InputComponent::sendAction(const QString action)
{
  QStringList actionsToSend;
  actionsToSend.append(action);
  emit hostInput(actionsToSend);
}

/////////////////////////////////////////////////////////////////////////////////////////
void InputComponent::setVolume(int volume)
{
  qDebug() << "InputComponent: setVolume" << volume;
  emit volumeChanged(volume);
}

/////////////////////////////////////////////////////////////////////////////////////////
void InputComponent::seekTo(qint64 position)
{
  qDebug() << "InputComponent: seekTo" << position << "ms";
  emit positionSeek(position);
}

/////////////////////////////////////////////////////////////////////////////////////////
void InputComponent::setRate(double rate)
{
  qDebug() << "InputComponent: setRate" << rate;
  emit rateChanged(rate);
}

/////////////////////////////////////////////////////////////////////////////////////////
void InputComponent::registerHostCommand(const QString& command, QObject* receiver, const char* slot)
{
  auto  recvSlot = new ReceiverSlot;
  recvSlot->m_receiver = receiver;
  recvSlot->m_slot = QMetaObject::normalizedSignature(slot);
  recvSlot->m_hasArguments = false;

  qDebug() << "Adding host command:" << qPrintable(command) << "mapped to"
               << qPrintable(QString(receiver->metaObject()->className()) + "::" + recvSlot->m_slot);

  m_hostCommands.insert(command, recvSlot);

  auto slotWithArgs = QString("%1(QString)").arg(QString::fromLatin1(recvSlot->m_slot)).toLatin1();
  auto slotWithoutArgs = QString("%1()").arg(QString::fromLatin1(recvSlot->m_slot)).toLatin1();
  if (recvSlot->m_receiver->metaObject()->indexOfMethod(slotWithArgs.data()) != -1)
  {
    qDebug() << "Host command maps to method with an argument.";
    recvSlot->m_hasArguments = true;
  }
  else if (recvSlot->m_receiver->metaObject()->indexOfMethod(slotWithoutArgs.data()) != -1)
  {
    qDebug() << "Host command maps to method without arguments.";
  }
  else
  {
    qCritical() << "Slot for host command" << command << "missing, or has incorrect signature:"
                << receiver->metaObject()->className() << "::" << slot;
  }
}

/////////////////////////////////////////////////////////////////////////////////////////
void InputComponent::registerHostCommand(const QString& command, std::function<void(void)> function)
{
  auto recvSlot = new ReceiverSlot;
  recvSlot->m_function = function;
  qDebug() << "Adding host command:" << qPrintable(command) << "mapped to anonymous function";
  m_hostCommands.insert(command, recvSlot);
}

/////////////////////////////////////////////////////////////////////////////////////////
void InputComponent::cancelAutoRepeat()
{
  m_autoRepeatTimer->stop();
  m_autoRepeatActions.clear();
}

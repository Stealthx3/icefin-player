// Refresh matching's KDE backend against a real compositor (2.0 step 6, D66). Run under QT_QPA_PLATFORM=wayland with
// ICEFIN_KDE_EXPECT=kwin (kwin_wayland --virtual) or ICEFIN_KDE_EXPECT=none (a compositor without KDE's output
// configuration, e.g. Weston); skipped otherwise. tests/icefin/web/refresh_kde.py starts both compositors in the lab.
// KWin's virtual output has one mode (1920x1080@60), so a real rate change isn't shown here: binding, reading the
// modes, applying a configuration, the restore record and the Gamescope rule are.
#include <QtTest>
#include <QGuiApplication>
#include <QJsonDocument>
#include <QJsonObject>
#include "icefin/display/DisplayManagerKde.h"

using namespace Icefin::Display;

// A skip has to return from the test function itself.
#define NEED_KWIN()                                                                                                    \
  if (!QGuiApplication::platformName().startsWith("wayland") || expect() != "kwin") QSKIP("needs kwin_wayland and ICEFIN_KDE_EXPECT=kwin")

class TestKdeOutput : public QObject
{
  Q_OBJECT
  QString m_record;
  QString expect() const { return qEnvironmentVariable("ICEFIN_KDE_EXPECT"); }
  static QString record(int w, int h, int mhz)
  {
    return QString::fromUtf8(QJsonDocument(QJsonObject{{"output", "Virtual-0"}, {"width", w}, {"height", h}, {"refreshMilliHz", mhz}}).toJson(QJsonDocument::Compact));
  }

private slots:
  void initTestCase()
  {
    setRestoreStore({[this] { return m_record; }, [this](const QString& v) { m_record = v; }});
  }
  void init() { m_record.clear(); }

  void backendMatchesCompositor()
  {
    if (!QGuiApplication::platformName().startsWith("wayland") || expect().isEmpty()) QSKIP("needs a Wayland compositor and ICEFIN_KDE_EXPECT");
    QScopedPointer<DisplayManager> m(createKdeManager(nullptr));
    QCOMPARE(!m.isNull(), expect() == "kwin");
  }

  void readsKwinOutputs()
  {
    NEED_KWIN();
    QScopedPointer<DisplayManager> m(createKdeManager(nullptr));
    QVERIFY(m && m->initialize());
    QCOMPARE(m->m_displays.size(), 1);
    QCOMPARE(m->m_displays[0]->m_name, QString("Virtual-0"));
    QVERIFY(!m->m_displays[0]->m_videoModes.isEmpty());
    const int cur = m->getCurrentDisplayMode(0);
    QVERIFY(cur >= 0);
    const DMVideoModePtr v = m->m_displays[0]->m_videoModes[cur];
    QCOMPARE(v->m_width, 1920);
    QCOMPARE(v->m_height, 1080);
    QVERIFY(qAbs(v->m_refreshRate - 60.0f) < 0.01f);
    QCOMPARE(m->getDisplayFromPoint(0, 0), 0);  // the window's (here the primary) screen, by name
    QCOMPARE(m->getMainDisplay(), 0);
  }

  void appliesAConfiguration()
  {
    NEED_KWIN();
    QScopedPointer<DisplayManager> m(createKdeManager(nullptr));
    QVERIFY(m && m->initialize());
    const int cur = m->getCurrentDisplayMode(0);
    QVERIFY(m->setDisplayMode(0, cur));  // KWin answers "applied"
    QCOMPARE(m->getCurrentDisplayMode(0), cur);
    QVERIFY(m_record.isEmpty());  // the record kept before the switch is dropped once the mode equals it
    QVERIFY(!m->setDisplayMode(0, 99));  // no such mode: refused before asking KWin
    QVERIFY(m_record.isEmpty());
  }

  void forgetsARecordItCantRestore()
  {
    NEED_KWIN();
    m_record = record(1280, 720, 60000);  // not a mode of this output
    QScopedPointer<DisplayManager> m(createKdeManager(nullptr));
    QVERIFY(m && m->initialize());
    QVERIFY(m_record.isEmpty());
  }

  void dropsARecordAlreadyInPlace()
  {
    NEED_KWIN();
    m_record = record(1920, 1080, 60000);  // what a run that crashed after restoring by hand would leave
    QScopedPointer<DisplayManager> m(createKdeManager(nullptr));
    QVERIFY(m && m->initialize());
    QVERIFY(m_record.isEmpty());
  }

  void keepsARecordForAMissingOutput()
  {
    NEED_KWIN();
    m_record = QString::fromUtf8(QJsonDocument(QJsonObject{{"output", "HDMI-A-1"}, {"width", 3840}, {"height", 2160}, {"refreshMilliHz", 60000}}).toJson(QJsonDocument::Compact));
    QScopedPointer<DisplayManager> m(createKdeManager(nullptr));
    QVERIFY(m && m->initialize());
    QVERIFY(!m_record.isEmpty());  // that output isn't connected (a TV switched off): kept for a later start
  }

  void fallsBackToUpstreamsMatcher()
  {
    NEED_KWIN();
    QScopedPointer<DisplayManager> m(createKdeManager(nullptr));
    QVERIFY(m && m->initialize());
    DMMatchMediaInfo info(23.976f, false);
    // DisplayCaps has no endpoint for a virtual output, so upstream's matcher picks; one mode, so that one.
    QCOMPARE(bestModeFor(m.data(), 0, 23.976f, info), m->getCurrentDisplayMode(0));
  }

  void neverInsideGamescope()
  {
    NEED_KWIN();
    qputenv("GAMESCOPE_WAYLAND_DISPLAY", "gamescope-0");
    QScopedPointer<DisplayManager> m(createKdeManager(nullptr));
    qunsetenv("GAMESCOPE_WAYLAND_DISPLAY");
    QVERIFY(m.isNull());
  }
};

QTEST_MAIN(TestKdeOutput)
#include "test_kde_output.moc"

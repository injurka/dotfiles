#include <QLocalSocket>
#include <LayerShellQt/Window>
#include <QCoreApplication>
#include <QDBusConnection>
#include <QGenericPlugin>
#include <QGuiApplication>
#include <QKeyEvent>
#include <QPointer>
#include <QProcess>
#include <QPropertyAnimation>
#include <QQmlContext>
#include <QQmlEngine>
#include <QQueue>
#include <QQuickItem>
#include <QQuickWindow>
#include <QScreen>
#include <QTimer>

class Bridge : public QObject {
  Q_OBJECT
  Q_CLASSINFO("D-Bus Interface", "org.end4.Vicinae")
  QPointer<QQuickWindow> window;
  QPointer<QObject> launcher, nav;
  // Temporary notifications (notably initial indexing) keep Vicinae expanded.
  // Limit the launcher frame to the header until the user actually searches.
  QPointer<QQuickItem> frame, search;
  bool clipped = false;
  int barHeight = 64;
  void clipHeader(bool enable) {
    if (!frame || !window || clipped == enable)
      return;
    clipped = enable;
    frame->setClip(enable);
    frame->setHeight(enable
                         ? barHeight + window->property("shadowPadding").toInt()
                         : window->property("frameSize").toSizeF().height());
    if (enable) {
      auto r = window->property("launcherRect").toRect();
      r.setHeight(barHeight);
      window->setMask(QRegion(r));
    } else
      window->setMask(QRegion(window->property("launcherRect").toRect()));
  }
  QLocalSocket channel;
  QProcess ipc;
  QPropertyAnimation results;
  QQueue<QStringList> queue;
  bool combined = false, grid = false;
  QString normalScope;
  QPointF previous;
  QString lastScreen;
  void flush() {
    if (queue.isEmpty() || ipc.state() != QProcess::NotRunning)
      return;
    ipc.start("/usr/bin/qs", queue.dequeue());
  }
  void send(QString action) {
    // A new visual state supersedes queued navigation for the previous grid.
    if (action == "close" || action == "hide" || action == "show")
      queue.clear();
    const auto runtime = qEnvironmentVariable("XDG_RUNTIME_DIR");
    if (window && window->screen() && !runtime.isEmpty() && ipc.state() == QProcess::NotRunning && queue.isEmpty()) {
      if (channel.state() == QLocalSocket::UnconnectedState)
        channel.connectToServer(runtime + "/end4-vicinae.sock");
      if (channel.state() == QLocalSocket::ConnectedState || channel.waitForConnected(2)) {
        auto msg = (action + "\t" + window->screen()->name() + "\t" +
                    QString::number(barHeight + 18) + "\n").toUtf8();
        if (channel.write(msg) == msg.size() && channel.flush())
          return;
        channel.abort();
      }
    }
    queue.enqueue({"-c", "ii", "ipc", "call", "search", "vicinae", "--", action,
                   window && window->screen() ? window->screen()->name()
                                              : QStringLiteral("auto"),
                   QString::number(barHeight + 18)});
    flush();
  }
  bool attach() {
    if (window && launcher && nav)
      return true;
    for (auto *w : QGuiApplication::allWindows()) {
      auto *quick = qobject_cast<QQuickWindow *>(w);
      if (!quick || !quick->property("launcherPosition").isValid())
        continue;
      auto *engine = qmlEngine(quick);
      if (!engine)
        continue;
      launcher = engine->singletonInstance<QObject *>("Vicinae", "Launcher");
      if (!launcher)
        continue;
      nav = launcher->property("nav").value<QObject *>();
      if (!nav)
        continue;
      window = quick;
      if (auto *ctx = qmlContext(quick))
        frame = qobject_cast<QQuickItem *>(ctx->objectForName("frame"));
      connect(window, &QQuickWindow::activeFocusItemChanged, this,
              &Bridge::watchInput);
      connect(launcher, SIGNAL(atRootChanged()), this, SLOT(sync()),
              Qt::QueuedConnection);
      connect(launcher, SIGNAL(toastActiveChanged()), this, SLOT(sync()),
              Qt::QueuedConnection);
      connect(launcher, SIGNAL(overlayChanged()), this, SLOT(sync()),
              Qt::QueuedConnection);
      watchInput();
      results.setTargetObject(window->findChild<QQuickItem *>("contentArea"));
      results.setPropertyName("opacity");
      results.setDuration(180);
      results.setEasingCurve(QEasingCurve::OutCubic);
      results.setStartValue(0.);
      results.setEndValue(1.);
      connect(launcher, SIGNAL(compactedChanged()), this, SLOT(sync()));
      connect(launcher, SIGNAL(searchTextUpdated(QString)), this,
              SLOT(refreshEmpty()), Qt::QueuedConnection);
      connect(launcher, SIGNAL(toastActiveChanged()), this,
              SLOT(refreshEmpty()), Qt::QueuedConnection);
      connect(window, &QWindow::visibleChanged, this, [this](bool visible) {
        if (!visible && combined) {
          clipHeader(false);
          if (!normalScope.isEmpty()) {
            LayerShellQt::Window::get(window)->setScope(normalScope);
            normalScope.clear();
          }
          combined = false;
          grid = false;
          send("close");
          results.stop();
          if (auto *area = results.targetObject())
            area->setProperty("opacity", 1.);
          window->setProperty("launcherPosition", previous);
        }
        sync();
      });
      connect(window, &QWindow::widthChanged, this, &Bridge::sync);
      connect(window, &QWindow::screenChanged, this, &Bridge::sync);
      connect(window, SIGNAL(launcherPositionChanged()), this, SLOT(place()));
      return true;
    }
    return false;
  }
private slots:
  void watchInput() {
    if (!window)
      return;
    auto *input = window->activeFocusItem();
    if (input && input != search && input->property("text").isValid() &&
        launcher && launcher->property("atRoot").toBool()) {
      if (search)
        disconnect(search, nullptr, this, nullptr);
      search = input;
      connect(search, SIGNAL(textChanged()), this, SLOT(refreshEmpty()),
              Qt::QueuedConnection);
      connect(search, SIGNAL(textChanged()), this, SLOT(sync()),
              Qt::QueuedConnection);
      if (!frame) {
        for (auto *ctx = qmlContext(input); ctx && !frame;
             ctx = ctx->parentContext())
          frame = qobject_cast<QQuickItem *>(ctx->objectForName("frame"));
      }
    }
    QTimer::singleShot(0, this, &Bridge::sync);
  }
  // Escape updates the input before navigation commits the empty query.
  // Re-evaluate only after the event, never overwrite a new keystroke.
  void refreshEmpty() {
    if (!combined || !window || !window->isVisible() || !launcher ||
        (grid && !clipped) || !launcher->property("atRoot").toBool() ||
        launcher->property("toastActive").toBool() ||
        panelOpen("actionPanel") || panelOpen("footerPanel") ||
        launcher->property("hasOverlay").toBool() ||
        launcher->property("hasCompleter").toBool())
      return;
    auto *input = window->activeFocusItem();
    if (input && input->property("text").isValid() &&
        input->property("text").toString().isEmpty() &&
        input->property("preeditText").toString().isEmpty())
      QMetaObject::invokeMethod(launcher, "forwardSearchText",
                                Q_ARG(QString, QString{}));
  }
  void place() {
    if (!combined || !window || !window->isVisible())
      return;
    const QPointF pos((window->width() - window->property("_w").toInt()) / 2,
                      10);
    if (window->property("launcherPosition").toPointF() != pos)
      window->setProperty("launcherPosition", pos);
  }
  bool panelOpen(const char *name) const {
    auto *panel = launcher->property(name).value<QObject *>();
    return panel && panel->property("open").toBool();
  }
  void sync() {
    if (!window || !launcher)
      return;
    if (!window->isVisible())
      return;
    if (!combined) {
      if (launcher->property("compacted").toBool())
        QMetaObject::invokeMethod(launcher, "expand");
      return;
    }
    place();
    bool show = launcher->property("compacted").toBool();
    if (show)
      barHeight = window->property("_contentH").toInt();
    bool fallback = !show && frame && search &&
                    search == window->activeFocusItem() &&
                    launcher->property("atRoot").toBool() &&
                    !panelOpen("actionPanel") && !panelOpen("footerPanel") &&
                    !launcher->property("hasOverlay").toBool() &&
                    !launcher->property("hasCompleter").toBool() &&
                    search->property("text").toString().isEmpty();
    clipHeader(fallback);
    show = show || fallback;
    QString screen = window->screen()->name();
    if (show != grid || (show && screen != lastScreen)) {
      if (!show && grid && results.targetObject())
        results.start();
      grid = show;
      lastScreen = screen;
      send(show ? "show" : "hide");
    }
  }

public:
  Bridge() {
    connect(&ipc, &QProcess::finished, this, [this] { flush(); });
    auto bus = QDBusConnection::sessionBus();
    bus.registerObject("/Launcher", this, QDBusConnection::ExportAllSlots);
    bus.registerService("org.end4.Vicinae");
    qApp->installEventFilter(this);
    QTimer::singleShot(1000, this, [this] { attach(); });
  }
  bool eventFilter(QObject *obj, QEvent *event) override {
    if (!grid || !combined || obj != window ||
        event->type() != QEvent::KeyPress)
      return false;
    auto *key = static_cast<QKeyEvent *>(event);
    if (key->modifiers() & (Qt::ControlModifier | Qt::AltModifier |
                            Qt::MetaModifier | Qt::ShiftModifier))
      return false;
    switch (key->key()) {
    case Qt::Key_Left:
      send("left");
      break;
    case Qt::Key_Right:
      send("right");
      break;
    case Qt::Key_Up:
      send("up");
      break;
    case Qt::Key_Down:
      send("down");
      break;
    case Qt::Key_Return:
    case Qt::Key_Enter:
      send("select");
      break;
    default:
      return false;
    }
    return true;
  }
public slots:
  QString State() {
    if (!attach())
      return "unavailable";
    auto r = window->property("launcherRect").toRect();
    if (clipped)
      r.setHeight(barHeight);
    return QString("%1 %2,%3 %4x%5")
        .arg(!window->isVisible() ? "closed"
             : !combined          ? "normal"
             : grid               ? "overview"
                                  : "search")
        .arg(r.x())
        .arg(r.y())
        .arg(r.width())
        .arg(r.height());
  }
  QString Toggle() {
    if (!attach())
      return "unavailable";
    if (combined && window->isVisible()) {
      QMetaObject::invokeMethod(nav, "closeWindow");
      return State();
    }
    previous = window->property("launcherPosition").toPointF();
    if (!window->isVisible()) {
      auto *layer = LayerShellQt::Window::get(window);
      normalScope = layer->scope();
      layer->setScope("vicinae-overview");
    }
    combined = true;
    QMetaObject::invokeMethod(launcher, "popToRoot");
    QMetaObject::invokeMethod(nav, "showWindow");
    watchInput();
    refreshEmpty();
    sync();
    return State();
  }
};
class Factory : public QGenericPlugin {
  Q_OBJECT
  Q_PLUGIN_METADATA(IID QGenericPluginFactoryInterface_iid FILE "bridge.json")
public:
  QObject *create(const QString &, const QString &) override {
    if (!QCoreApplication::applicationFilePath().endsWith("/vicinae-server"))
      return nullptr;
    qunsetenv("QT_QPA_GENERIC_PLUGINS");
    qunsetenv("QT_PLUGIN_PATH");
    return new Bridge;
  }
};
#include "bridge.moc"

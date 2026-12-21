import "quickshellBar"
import qs
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import Quickshell
import Quickshell.Wayland
import Quickshell.Io
import qs.services
import qs.modules.common
import qs.modules.common.widgets

Button {
        id: control
        property real buttonRadius: 12
        property color colBackground: Appearance.colors.colLayer1
        property color colBackgroundHover: Appearance.colors.colLayer1Hover
        property color colRipple: colBackgroundHover
        property bool toggled: false
        hoverEnabled: true
        Accessible.name: ToolTip.text
        padding: 0
        background: Rectangle {
            radius: control.buttonRadius
            color: control.down ? Qt.darker(control.colBackgroundHover, 1.08)
                : control.hovered ? control.colBackgroundHover : control.colBackground
            border.width: control.activeFocus ? 1 : 0
            border.color: Appearance.m3colors.m3primary
        }
        HoverHandler { cursorShape: Qt.PointingHandCursor }
    }

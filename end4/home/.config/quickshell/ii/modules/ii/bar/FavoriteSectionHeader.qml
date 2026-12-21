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

RowLayout {
        id: secHeader
        property string title: ""
        property string icon: ""
        property string badge: ""
        property color accent: Appearance.m3colors.m3onSurfaceVariant
        Layout.fillWidth: true
        Layout.topMargin: 8
        Layout.bottomMargin: 0
        spacing: 7

        MaterialSymbol {
            visible: secHeader.icon !== ""
            renderType: Text.QtRendering
            renderTypeQuality: Text.HighRenderTypeQuality
            font.hintingPreference: Font.PreferNoHinting
            text: secHeader.icon
            iconSize: 15
            color: secHeader.accent
        }

        StyledText {
            renderType: Text.QtRendering
            renderTypeQuality: Text.HighRenderTypeQuality
            font.hintingPreference: Font.PreferNoHinting
            text: secHeader.title
            font.pixelSize: 12
            font.letterSpacing: 0
            font.weight: Font.DemiBold
            color: secHeader.accent
        }

        Item { Layout.fillWidth: true }

        Rectangle {
            visible: secHeader.badge !== ""
            implicitHeight: 18
            implicitWidth: badgeText.implicitWidth + 14
            radius: 9
            color: Qt.alpha(secHeader.accent, 0.12)

            StyledText {
                id: badgeText
                anchors.centerIn: parent
                renderType: Text.QtRendering
                renderTypeQuality: Text.HighRenderTypeQuality
                font.hintingPreference: Font.PreferNoHinting
                text: secHeader.badge
                font.pixelSize: 10
                font.weight: Font.Medium
                color: secHeader.accent
            }
        }
    }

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
        id: card
        property real buttonRadius: 12
        property string label: ""
        property string description: ""
        property string symbol: "auto_awesome"
        property var trigger: () => {}
        property bool featured: false

        Layout.fillWidth: true
        implicitHeight: featured ? 68 : 60
        padding: 0
        hoverEnabled: true
        Accessible.name: label
        Accessible.description: description

        background: Rectangle {
            radius: card.buttonRadius
            color: card.down ? Qt.darker(Appearance.colors.colLayer1Hover, 1.08)
                : card.hovered ? Appearance.colors.colLayer1Hover
                : card.featured ? Appearance.colors.colPrimaryContainer : "transparent"
            border.width: card.activeFocus ? 2 : 0
            border.color: Appearance.m3colors.m3primary

            Behavior on border.color { ColorAnimation { duration: 150 } }
            Behavior on color { ColorAnimation { duration: 150 } }
        }
        HoverHandler { cursorShape: Qt.PointingHandCursor }
        onClicked: trigger()

        contentItem: Item {
            Rectangle {
                id: iconContainer
                anchors.left: parent.left
                anchors.leftMargin: 13
                anchors.verticalCenter: parent.verticalCenter
                width: 36
                height: 36
                radius: 12
                color: card.featured ? Qt.alpha(Appearance.m3colors.m3primary, 0.12) : "transparent"

                MaterialSymbol {
                    renderType: Text.QtRendering
                    renderTypeQuality: Text.HighRenderTypeQuality
                    font.hintingPreference: Font.PreferNoHinting
                    anchors.centerIn: parent
                    text: card.symbol
                    iconSize: card.featured ? 23 : 20
                    color: card.featured ? Appearance.colors.colOnPrimaryContainer : Appearance.m3colors.m3onSurfaceVariant
                }
            }

            Column {
                anchors.left: iconContainer.right
                anchors.leftMargin: 12
                anchors.right: indicatorIcon.left
                anchors.rightMargin: 6
                anchors.verticalCenter: parent.verticalCenter
                spacing: 2

                StyledText {
                    renderType: Text.QtRendering
                    renderTypeQuality: Text.HighRenderTypeQuality
                    font.hintingPreference: Font.PreferNoHinting
                    width: parent.width
                    text: card.label
                    color: card.featured ? Appearance.colors.colOnPrimaryContainer : Appearance.m3colors.m3onSurface
                    font.pixelSize: 14
                    font.weight: Font.DemiBold
                    elide: Text.ElideRight
                }

                StyledText {
                    renderType: Text.QtRendering
                    renderTypeQuality: Text.HighRenderTypeQuality
                    font.hintingPreference: Font.PreferNoHinting
                    width: parent.width
                    text: card.description
                    font.pixelSize: 11
                    color: card.featured ? Appearance.colors.colOnPrimaryContainer : Appearance.m3colors.m3onSurfaceVariant
                    elide: Text.ElideRight

                    Behavior on color { ColorAnimation { duration: 150 } }
                }
            }

            MaterialSymbol {
                id: indicatorIcon
                renderType: Text.QtRendering
                renderTypeQuality: Text.HighRenderTypeQuality
                font.hintingPreference: Font.PreferNoHinting
                anchors.right: parent.right
                anchors.rightMargin: 13
                anchors.verticalCenter: parent.verticalCenter
                text: "arrow_forward"
                iconSize: 15
                color: card.featured ? Appearance.colors.colOnPrimaryContainer : Appearance.m3colors.m3onSurfaceVariant
                opacity: card.hovered || card.activeFocus || card.featured ? 1 : 0

                Behavior on opacity { NumberAnimation { duration: 150 } }
                Behavior on color { ColorAnimation { duration: 150 } }
            }
        }
    }


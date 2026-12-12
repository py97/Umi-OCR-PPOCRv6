// ==============================================
// =============== 功能页：表格识别 ===============
// ==============================================

import QtQuick 2.15
import QtQuick.Controls 2.15

import ".."
import "../../Widgets"
import "../../Widgets/ImageViewer"

TabPage {
    id: tabPage
    configsComp: IndraTableConfigs {}
    property string msnState: "none" // none run

    // 当前结果
    property var curTables: []
    property int curIndex: 0
    property string curMarkdown: ""
    property string curText: ""

    // ========================= 【逻辑】 =========================

    function screenshot() {
        qmlapp.imageManager.screenshot(screenshotEnd)
    }
    function screenshotEnd(clipID) {
        popMainWindow()
        if(!clipID) return
        const configDict = configsComp.getValueDict()
        tabPage.callPy("ocrImgID", clipID, configDict)
        qmlapp.tab.showTabPageObj(tabPage)
        imageText.showImgID(clipID)
    }
    function paste() {
        popMainWindow()
        const res = qmlapp.imageManager.getPaste()
        if(res.error) {
            qmlapp.popup.simple(qsTr("获取剪贴板异常"), res.error)
            return
        }
        if(res.text) {
            qmlapp.popup.simple(qsTr("剪贴板中为文本"), res.text)
            return
        }
        qmlapp.tab.showTabPageObj(tabPage)
        if(res.imgID) {
            imageText.showImgID(res.imgID)
            const configDict = configsComp.getValueDict()
            tabPage.callPy("ocrImgID", res.imgID, configDict)
        }
        else if(res.paths) {
            ocrPaths(res.paths)
        }
    }
    function ocrPaths(paths) {
        popMainWindow()
        qmlapp.asynFilesLoader.run(paths,"image",false,function(ps){
            if(!ps || ps.length < 1) {
                qmlapp.popup.simple(qsTr("无有效图片"), "")
                return
            }
            const configDict = configsComp.getValueDict()
            imageText.showPath(ps[0])
            tabPage.callPy("ocrPaths", ps, configDict)
        })
    }
    function msnStop() {
        tabPage.callPy("msnStop")
    }

    // ========================= 【python调用qml】 =========================

    function setRunning(flag) {
        msnState = flag ? "run" : "none"
        if(flag) tabPanel.currentIndex = 0 // 开跑就切到「表格」
    }

    function onTableGet(result, imgID, imgPath) {
        curTables = result.tables || []
        curMarkdown = result.markdown || ""
        curText = result.text || ""
        curIndex = 0
        if(imgID) imageText.showImgID(imgID)
        else if(imgPath) imageText.showPath(imgPath)
        const copy = configsComp.getValue("action.copy")
        if(copy && curTables.length > 0) {
            const fmt = configsComp.getValue("action.format")
            copyTable(curTables[0], fmt)
        }
        if(curTables.length === 0) {
            qmlapp.popup.simple(qsTr("未识别到表格"), qsTr("已识别为普通文本，可在“全文”查看"), "inside")
        } else {
            qmlapp.popup.simple(qsTr("识别到%1个表格").arg(curTables.length), "", "inside")
        }
        tabPanel.currentIndex = 0 // 自动切到「表格」
        popMainWindow()
    }

    function onTableError(msg) {
        qmlapp.popup.message(qsTr("表格识别异常"), msg || qsTr("未知错误"), "error")
    }

    // ========================= 【表格操作】 =========================

    function copyTable(tb, fmt) {
        let text = ""
        if(fmt === "html") text = tb.html
        else if(fmt === "tsv") text = tb.tsv
        else text = tb.markdown
        qmlapp.utilsConnector.copyText(text)
        qmlapp.popup.simple(qsTr("已复制到剪贴板"), "", "inside")
    }

    function copyCurrent() {
        if(curIndex < 0 || curIndex >= curTables.length) return
        const fmt = configsComp.getValue("action.format")
        copyTable(curTables[curIndex], fmt)
    }

    function nextTable() {
        const n = curTables.length
        if(n < 2) return
        curIndex = (curIndex + 1) % n
    }

    function popMainWindow() {
        if(qmlapp.mainWin.getVisibility()) return
        Qt.callLater(function(){
            qmlapp.mainWin.loadGeometry(false)
            qmlapp.mainWin.setVisibility(true)
        })
    }

    // ========================= 【布局】 =========================

    // 左侧栏。主区域为左右双栏且左栏隐藏时，才显示左侧栏。
    Item {
        id: leftCtrlPanel
        anchors.left: parent.left
        anchors.top: parent.top
        anchors.bottom: parent.bottom
        // 展示条件
        visible: doubleLayout.isRow && doubleLayout.hideAB === 1
        anchors.leftMargin: visible ? size_.smallSpacing : 0
        width: visible ? size_.line * 1.5 : 0

        Column {
            anchors.top: parent.top
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.rightMargin: -size_.smallSpacing // 负间距，增加空间利用
            spacing: size_.spacing

            Item {
                anchors.left: parent.left
                anchors.right: parent.right
                height: width
            }

            IconButton {
                anchors.left: parent.left
                anchors.right: parent.right
                height: width
                icon_: "screenshot"
                color: theme.textColor
                toolTip: qsTr("屏幕截图")
                onClicked: tabPage.screenshot()
            }
            IconButton {
                anchors.left: parent.left
                anchors.right: parent.right
                height: width
                icon_: "paste"
                color: theme.textColor
                toolTip: qsTr("粘贴图片")
                onClicked: tabPage.paste()
            }
            IconButton {
                visible: msnState==="run"
                anchors.left: parent.left
                anchors.right: parent.right
                height: width
                icon_: "stop"
                color: theme.noColor
                toolTip: qsTr("停止任务")
                onClicked: tabPage.msnStop()
            }
        }
    }

    // 主区域：可切换双栏面板
    DoubleSwitchableLayout {
        id: doubleLayout
        saveKey: "IndraTable_1"
        anchors.left: leftCtrlPanel.right
        anchors.top: parent.top
        anchors.bottom: parent.bottom
        anchors.right: parent.right

        // 面板A：图像展示
        itemA: Panel {
            anchors.fill: parent
            clip: true

            // 顶部控制栏
            Item {
                id: dLeftTop
                anchors.top: parent.top
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.margins: size_.spacing
                anchors.bottomMargin: 0
                height: size_.line * 1.5
                clip: true

                // 靠右：上下文工具组
                Row {
                    id: dLeftTopR
                    anchors.top: parent.top
                    anchors.right: parent.right
                    anchors.bottom: parent.bottom
                    spacing: size_.smallSpacing

                    // 停止任务（仅运行时出现）
                    Button_ {
                        anchors.top: parent.top
                        anchors.bottom: parent.bottom
                        visible: msnState==="run"
                        text_: qsTr("停止任务")
                        textColor_: theme.noColor
                        onClicked: tabPage.msnStop()
                    }

                    // 显示文字
                    CheckButton {
                        anchors.top: parent.top
                        anchors.bottom: parent.bottom
                        text_: qsTr("文字")
                        toolTip: qsTr("在图片上叠加显示识别文字")
                        checked: imageText.showOverlay
                        enabledAnime: true
                        onCheckedChanged: imageText.showOverlay = checked
                    }
                    IconButtonBar {
                        anchors.top: parent.top
                        anchors.bottom: parent.bottom
                        btnList: [
                            {
                                icon: "save",
                                onClicked: function() { imageText.saveImage() },
                                toolTip: tr("保存图片"),
                            },
                            {
                                icon: "full_screen",
                                onClicked: function() { imageText.imageFullFit() },
                                toolTip: tr("图片大小：适应窗口"),
                            },
                            {
                                icon: "one_to_one",
                                onClicked: function() { imageText.imageScaleAddSub() },
                                toolTip: tr("图片大小：实际"),
                            },
                        ]
                    }
                    // 百分比显示
                    Text_ {
                        anchors.top: parent.top
                        anchors.bottom: parent.bottom
                        verticalAlignment: Text.AlignVCenter
                        horizontalAlignment: Text.AlignRight
                        text: (imageText.scale*100).toFixed(0) + "%"
                        color: theme.subTextColor
                        width: size_.line * 2.5
                    }
                }
            }

            // 图片预览区域
            ImageWithText {
                id: imageText
                anchors.top: dLeftTop.bottom
                anchors.bottom: parent.bottom
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.margins: size_.spacing
                anchors.topMargin: size_.smallSpacing

                Loading {
                    visible: msnState==="run"
                    anchors.centerIn: parent
                }
                DefaultTips {
                    visibleFlag: msnState
                    anchors.fill: parent
                    tips: qsTr("截图、拖入或粘贴表格图片")
                }
            }
        }

        // 面板B：表格 / 全文 / 设置
        itemB: Panel {
            anchors.fill: parent

            TabPanel {
                id: tabPanel
                anchors.fill: parent
                anchors.margins: size_.spacing
                isMenuTop: doubleLayout.isRow
                menuHeight: size_.line * 1.5

                // 表格视图
                Item {
                    id: tableView
                    anchors.fill: parent
                    property alias ctrlBar: tableCtrlBar

                    Row {
                        id: tableCtrlBar
                        spacing: size_.smallSpacing

                        Button_ {
                            anchors.top: parent.top
                            anchors.bottom: parent.bottom
                            visible: tabPage.curTables.length > 1
                            text_: qsTr("第 %1/%2 个")
                                    .arg(tabPage.curTables.length > 0 ? tabPage.curIndex + 1 : 0)
                                    .arg(tabPage.curTables.length)
                            toolTip: qsTr("切换到下一个表格")
                            onClicked: tabPage.nextTable()
                        }
                        Button_ {
                            anchors.top: parent.top
                            anchors.bottom: parent.bottom
                            text_: qsTr("复制表格")
                            enabled: tabPage.curTables.length > 0
                            onClicked: tabPage.copyCurrent()
                        }
                    }

                    TextEdit_ {
                        id: tableArea
                        anchors.fill: parent
                        readOnly: true
                        textFormat: TextEdit.MarkdownText
                        text: {
                            const n = tabPage.curTables.length
                            if(n === 0) return tabPage.curMarkdown
                            const i = Math.min(tabPage.curIndex, n - 1)
                            return tabPage.curTables[i].markdown
                        }
                    }
                    Text_ {
                        anchors.centerIn: parent
                        visible: tableArea.text.length === 0
                        text: qsTr("识别结果将显示在这里")
                        color: theme.subTextColor
                    }
                }

                // 全文视图
                Item {
                    id: allTextView
                    anchors.fill: parent
                    property alias ctrlBar: allTextCtrlBar

                    Row {
                        id: allTextCtrlBar
                        spacing: size_.smallSpacing

                        Button_ {
                            anchors.top: parent.top
                            anchors.bottom: parent.bottom
                            text_: qsTr("复制全文")
                            enabled: tabPage.curMarkdown.length > 0
                            onClicked: {
                                qmlapp.utilsConnector.copyText(tabPage.curMarkdown)
                                qmlapp.popup.simple(qsTr("已复制到剪贴板"), "", "inside")
                            }
                        }
                    }

                    TextEdit_ {
                        id: allTextArea
                        anchors.fill: parent
                        readOnly: true
                        textFormat: TextEdit.MarkdownText
                        text: tabPage.curMarkdown
                    }
                    Text_ {
                        anchors.centerIn: parent
                        visible: allTextArea.text.length === 0
                        text: qsTr("识别结果将显示在这里")
                        color: theme.subTextColor
                    }
                }

                tabsModel: [
                    {
                        "key": "table",
                        "title": qsTr("表格"),
                        "component": tableView,
                    },
                    {
                        "key": "allText",
                        "title": qsTr("全文"),
                        "component": allTextView,
                    },
                    {
                        "key": "configs",
                        "title": qsTr("设置"),
                        "component": configsComp.panelComponent,
                    },
                ]
            }
        }
    }

    // 鼠标拖入图片
    DropArea_ {
        anchors.fill: parent
        callback: tabPage.ocrPaths
    }
}

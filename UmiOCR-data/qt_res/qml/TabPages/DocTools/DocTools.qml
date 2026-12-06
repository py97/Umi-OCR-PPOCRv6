// ==============================================
// =============== 功能页：文档处理 ===============
// 复刻 lw.PPOCR.C WinForms 文档工具（7 种模式）
// ==============================================

import QtQuick 2.15
import QtQuick.Controls 2.15

import ".."
import "../../Widgets"
import "../../Widgets/ImageViewer"

TabPage {
    id: tabPage
    configsComp: DocToolsConfigs {}
    property string msnState: "none" // none / run

    // 当前结果
    property var curBoxes: []
    property string curText: ""
    property string curHtml: ""
    property string curImgID: ""   // 当前显示的图片（imgID）
    property string curPath: ""    // 当前显示的图片（文件路径）

    // 模式与语言（与 Python 侧 MODES 对应）
    property var modeKeys: ["ocr", "orient", "layout", "tablecls", "tablehtml", "unwarp", "seal"]
    property var modeNames: [qsTr("完整 OCR"), qsTr("整页方向"), qsTr("版面分析"),
                             qsTr("表格分类"), qsTr("表格转 HTML"), qsTr("展平并识别"), qsTr("印章识别")]

    // 配置项缓存（响应式，供按钮文字使用）
    property string modeKey: "ocr"
    property string langKey: "tiny"
    property bool orientOn: true

    // 配置组件尚未初始化完成时 valueDict 还不存在，延后一拍再读
    Component.onCompleted: Qt.callLater(reloadConfigs)
    onShowPage: reloadConfigs()

    function reloadConfigs() {
        try {
            const m = configsComp.getValue("opt.mode")
            if(m !== undefined && m !== null && m !== "") modeKey = m
            const l = configsComp.getValue("opt.lang")
            if(l !== undefined && l !== null && l !== "") langKey = l
            const o = configsComp.getValue("opt.orient")
            if(o !== undefined && o !== null) orientOn = !!o
        } catch(e) {
            // 配置尚未就绪，保持默认值
        }
    }
    // 运行前重新读一次配置（不做实时监听，避免频繁重算）
    function syncFromConfigs() {
        reloadConfigs()
    }
    function modeName() {
        const i = modeKeys.indexOf(modeKey)
        return i < 0 ? modeNames[0] : modeNames[i]
    }
    function setMode(k) {
        modeKey = k
        tabPage.setValue("opt.mode", k)
    }

    // ========================= 【逻辑】 =========================

    function screenshot() {
        qmlapp.imageManager.screenshot(screenshotEnd)
    }
    function screenshotEnd(clipID) {
        popMainWindow()
        if(!clipID) return
        curImgID = clipID; curPath = ""
        imageText.showImgID(clipID)
        qmlapp.tab.showTabPageObj(tabPage)
        syncFromConfigs()
        tabPage.callPy("runImgID", clipID, modeKey, langKey, orientOn)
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
            curImgID = res.imgID; curPath = ""
            imageText.showImgID(res.imgID)
            syncFromConfigs()
            tabPage.callPy("runImgID", res.imgID, modeKey, langKey, orientOn)
        } else if(res.paths) {
            runPaths(res.paths)
        }
    }
    function runPaths(paths) {
        popMainWindow()
        qmlapp.asynFilesLoader.run(paths, "image", false, function(ps) {
            if(!ps || ps.length < 1) {
                qmlapp.popup.simple(qsTr("无有效图片"), "")
                return
            }
            curImgID = ""; curPath = ps[0]
            imageText.showPath(ps[0])
            syncFromConfigs()
            tabPage.callPy("runPaths", ps, modeKey, langKey, orientOn)
        })
    }
    function msnStop() {
        tabPage.callPy("msnStop")
    }

    // ========================= 【python调用qml】 =========================

    function setRunning(flag) {
        msnState = flag ? "run" : "none"
        if(flag) tabPanel.currentIndex = 0 // 开跑就切到「结果」
    }

    function onDocResult(result) {
        curText = result.text || ""
        curHtml = result.html || ""
        curBoxes = result.boxes || []
        if(result.imagePath) { curImgID = ""; curPath = result.imagePath; imageText.showPath(result.imagePath) }
        // 叠加框：复用内置文本框叠加层
        if(curBoxes.length > 0)
            imageText.showTextBoxes({ "code": 100, "data": curBoxes })
        tabPanel.currentIndex = 0 // 自动切到「结果」
        popMainWindow()
    }

    function onDocError(msg) {
        qmlapp.popup.message(qsTr("文档处理异常"), msg || qsTr("未知错误"), "error")
    }

    // ========================= 【操作】 =========================

    function copyResult() {
        if(curText.length < 1) return
        qmlapp.utilsConnector.copyText(curText)
        qmlapp.popup.simple(qsTr("已复制到剪贴板"), "", "inside")
    }

    function copyHtml() {
        if(curHtml.length < 1) {
            qmlapp.popup.simple(qsTr("没有表格 HTML"), qsTr("仅“表格转 HTML”模式可用"), "inside")
            return
        }
        qmlapp.utilsConnector.copyText(curHtml)
        qmlapp.popup.simple(qsTr("已复制 HTML 到剪贴板"), "", "inside")
    }

    // 用当前已显示的图片重跑当前模式
    function rerun() {
        syncFromConfigs()
        if(curImgID !== "")
            tabPage.callPy("runImgID", curImgID, modeKey, langKey, orientOn)
        else if(curPath !== "")
            tabPage.callPy("runPaths", [curPath], modeKey, langKey, orientOn)
    }

    function popMainWindow() {
        if(qmlapp.mainWin.getVisibility()) return
        Qt.callLater(function() {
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
        saveKey: "DocTools_1"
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

                // 靠左：模式与运行
                Row {
                    id: dLeftTopL
                    anchors.top: parent.top
                    anchors.bottom: parent.bottom
                    anchors.left: parent.left
                    spacing: size_.smallSpacing

                    Button_ {
                        id: modeBtn
                        anchors.top: parent.top
                        anchors.bottom: parent.bottom
                        text_: tabPage.modeName() + "  🔽"
                        toolTip: qsTr("选择处理模式")
                        onClicked: modeMenu.open()

                        // 菜单以按钮为父，y 贴到按钮下沿，弹出位置就跟着按钮走
                        Menu {
                            id: modeMenu
                            parent: modeBtn
                            y: modeBtn.height
                            Repeater {
                                model: tabPage.modeKeys
                                MenuItem {
                                    text: tabPage.modeNames[index]
                                    onTriggered: tabPage.setMode(tabPage.modeKeys[index])
                                }
                            }
                        }
                    }
                    Button_ {
                        anchors.top: parent.top
                        anchors.bottom: parent.bottom
                        text_: qsTr("运行")
                        enabled: msnState !== "run" && (curImgID !== "" || curPath !== "")
                        onClicked: tabPage.rerun()
                    }
                }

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
                        toolTip: qsTr("在图片上叠加显示识别区域")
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
                    tips: qsTr("截图、拖入或粘贴图片")
                }
            }
        }

        // 面板B：结果 / 设置
        itemB: Panel {
            anchors.fill: parent

            TabPanel {
                id: tabPanel
                anchors.fill: parent
                anchors.margins: size_.spacing
                isMenuTop: doubleLayout.isRow // 左右布局时，菜单在顶部；上下布局时菜单在底部
                menuHeight: size_.line * 1.5

                // 结果视图
                Item {
                    id: resultView
                    anchors.fill: parent
                    property alias ctrlBar: resultCtrlBar

                    Row {
                        id: resultCtrlBar
                        spacing: size_.smallSpacing

                        Button_ {
                            anchors.top: parent.top
                            anchors.bottom: parent.bottom
                            text_: qsTr("复制结果")
                            enabled: tabPage.curText.length > 0
                            onClicked: tabPage.copyResult()
                        }
                        Button_ {
                            anchors.top: parent.top
                            anchors.bottom: parent.bottom
                            text_: qsTr("复制 HTML")
                            enabled: tabPage.curHtml.length > 0
                            onClicked: tabPage.copyHtml()
                        }
                    }

                    TextEdit_ {
                        id: resultArea
                        anchors.fill: parent
                        readOnly: true
                        text: tabPage.curText
                    }
                    Text_ {
                        anchors.centerIn: parent
                        visible: resultArea.text.length === 0
                        text: qsTr("识别结果将显示在这里")
                        color: theme.subTextColor
                    }
                }

                tabsModel: [
                    {
                        "key": "result",
                        "title": qsTr("结果"),
                        "component": resultView,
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
        callback: tabPage.runPaths
    }
}

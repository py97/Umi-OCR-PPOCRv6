// ==============================================
// =============== 文档处理 配置项 ===============
// ==============================================

import QtQuick 2.15
import "../../Configs"

Configs {
    category_: "DocTools"

    configDict: {
        "opt": {
            "title": qsTr("处理选项"),
            "type": "group",

            "mode": {
                "title": qsTr("模式"),
                "toolTip": qsTr("与作者 WinForms 工具一致的 7 种文档处理模式"),
                "optionsList": [
                    ["ocr", qsTr("完整 OCR")],
                    ["orient", qsTr("整页方向")],
                    ["layout", qsTr("版面分析")],
                    ["tablecls", qsTr("表格分类")],
                    ["tablehtml", qsTr("表格转 HTML")],
                    ["unwarp", qsTr("展平并识别")],
                    ["seal", qsTr("印章识别")],
                ],
                "default": "ocr",
            },
            "lang": {
                "title": qsTr("识别语言"),
                "toolTip": qsTr("仅“完整 OCR”模式生效。Tiny 为中文，其余为多语言模型"),
                "optionsList": [
                    ["tiny", qsTr("Tiny（中文）")],
                    ["en", qsTr("en 英文")],
                    ["latin", qsTr("latin 拉丁")],
                    ["korean", qsTr("korean 韩文")],
                    ["arabic", qsTr("arabic 阿拉伯")],
                    ["cyrillic", qsTr("cyrillic 西里尔")],
                    ["eslav", qsTr("eslav 俄文")],
                    ["el", qsTr("el 希腊")],
                    ["devanagari", qsTr("devanagari 天城")],
                    ["ta", qsTr("ta 泰米尔")],
                    ["te", qsTr("te 泰卢固")],
                    ["th", qsTr("th 泰文")],
                ],
                "default": "tiny",
            },
            "orient": {
                "title": qsTr("整页扶正"),
                "toolTip": qsTr("识别前先判断整页方向并转正。仅“完整 OCR”模式生效"),
                "default": true,
            },
        },
        "other": {
            "title": " ",
            "type": "group",
            "simpleNotificationType": {
                "type": "var",
                "default": "default",
                "save": false,
            },
        },
    }
}

// ==============================================
// =============== 表格识别 配置项 ===============
// ==============================================

import QtQuick 2.15
import "../../Configs"

Configs {
    category_: "IndraTable"

    configDict: {
        "action": {
            "title": qsTr("识别后的操作"),
            "type": "group",
            "copy": {
                "title": qsTr("自动复制首个表格"),
                "toolTip": qsTr("识别到表格时，自动把 Markdown 复制到剪贴板"),
                "default": true,
            },
            "format": {
                "title": qsTr("复制格式"),
                "optionsList": [
                    ["markdown", qsTr("Markdown")],
                    ["html", qsTr("HTML")],
                    ["tsv", qsTr("TSV（Excel）")],
                ],
                "default": "markdown",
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

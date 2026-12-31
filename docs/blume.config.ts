import { defineConfig } from "blume";

// 翻訳で共通の画面ラベルの表記規則。MMD Renderウィンドウのラベルは日本語固定。
const uiLabelStyle =
  " Write Maya and MMD Editor UI labels in English even if the source shows them in Japanese. The MMD Render window is Japanese-only: keep its labels (セルフ影, 影距離（保存値）, MMDライトを作成, 再読込) and add a translation in parentheses.";

export default defineConfig({
  title: "Maya MMD Tools",
  description: "MayaでMMDのPMD/PMX/VMDを読み込み、編集、書き出しするためのツールのドキュメントです。",
  feedback: false,
  deployment: {
    site: "https://yohawing.github.io",
    base: "/maya_mmd_tools"
  },
  github: {
    owner: "yohawing",
    repo: "maya_mmd_tools",
    branch: "develop/docs"
  },
  // 日本語を正本とし、npm run translate で翻訳を更新する。
  i18n: {
    defaultLocale: "ja",
    locales: [
      { code: "ja", label: "日本語" },
      { code: "en", label: "English", style: "Use clear English for Maya users. Keep English UI labels exactly as shown and omit redundant parenthetical translations of the same label." + uiLabelStyle },
      { code: "zh-CN", label: "简体中文", style: "Use Simplified Chinese for mainland China. Keep English UI labels as shown in the screenshots, with Chinese explanations." + uiLabelStyle },
      { code: "zh-TW", label: "繁體中文", style: "Use Traditional Chinese and Taiwanese terminology. Keep English UI labels as shown in the screenshots, with Chinese explanations." + uiLabelStyle }
    ]
  },
  content: {
    root: ".",
    exclude: [
      "node_modules/**",
      "dist/**",
      ...(process.argv.includes("translate") ? ["api/reference.md"] : []),
      "**/_*",
      "**/.*",
      "README_ja.md",
      "RELEASE.md",
      "plugin-api.md",
      "plans/**",
      "Maya MMDツール UIプロトタイプ/**",
      "**/*.html"
    ]
  },
  navigation: {
    repo: true,
    sidebar: {
      display: "group"
    },
    tabs: [
      { label: { ja: "ドキュメント", en: "Documentation", "zh-CN": "文档", "zh-TW": "文件" }, path: "/" },
      { label: { ja: "API", en: "API", "zh-CN": "API", "zh-TW": "API" }, path: "/api" }
    ]
  }
});

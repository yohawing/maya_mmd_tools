import { fileURLToPath } from "node:url";
import { defineConfig } from "blume";

// 原稿フォルダ（docs-site の外）。dev サーバーで画像を配信できるよう Vite の許可リストに加える。
// Blume は docs-site/package-lock.json をワークスペースのルートとみなすため、既定では許可されない。
const contentDir = fileURLToPath(new URL("../docs", import.meta.url));

export default defineConfig({
  integrations: [
    {
      name: "allow-content-dir",
      hooks: {
        "astro:config:setup": ({ updateConfig }) => {
          updateConfig({ vite: { server: { fs: { allow: [contentDir] } } } });
        }
      }
    }
  ],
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
    branch: "main"
  },
  // 日本語を正本とし、npm run translate で翻訳を更新する。
  i18n: {
    defaultLocale: "ja",
    locales: [
      { code: "ja", label: "日本語" },
      { code: "en", label: "English", style: "Use clear English for Maya users. Keep English UI labels exactly as shown and omit redundant parenthetical translations of the same label." },
      { code: "zh-CN", label: "简体中文", style: "Use Simplified Chinese for mainland China. Keep English UI labels as shown in the screenshots, with Chinese explanations." },
      { code: "zh-TW", label: "繁體中文", style: "Use Traditional Chinese and Taiwanese terminology. Keep English UI labels as shown in the screenshots, with Chinese explanations." }
    ]
  },
  content: {
    root: "../docs",
    exclude: [
      "**/_*",
      "**/.*",
      "README_ja.md",
      "control-rig-arm-ik.md", // README_ja.mdから参照するGitHub用の資料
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
    tabs: [{ label: { ja: "ドキュメント", en: "Documentation", "zh-CN": "文档", "zh-TW": "文件" }, path: "/" }]
  }
});

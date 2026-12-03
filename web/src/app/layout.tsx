import type { Metadata } from "next";
import { LXGW_WenKai_TC, Noto_Sans_TC } from "next/font/google";
import "./globals.css";

// 中文字型很大：preload: false，由 Google Fonts 的 unicode-range 分片按需載入
const notoSans = Noto_Sans_TC({
  variable: "--font-noto-sans-tc",
  weight: ["400", "500", "700"],
  preload: false,
});

// 總分與評語用文楷，像營養師手寫的批改
const wenkai = LXGW_WenKai_TC({
  variable: "--font-wenkai",
  weight: ["400", "700"],
  preload: false,
});

export const metadata: Metadata = {
  title: "一日飲食評分",
  description: "寫下一整天吃了什麼，依你的減重目標評分",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="zh-Hant" className={`${notoSans.variable} ${wenkai.variable} h-full antialiased`}>
      <body className="min-h-full font-sans">{children}</body>
    </html>
  );
}

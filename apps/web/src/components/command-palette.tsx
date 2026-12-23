"use client";

import { ArrowUpDown, CornerDownLeft } from "lucide-react";
import {
  type KeyboardEvent,
  useCallback,
  useEffect,
  useId,
  useMemo,
  useRef,
  useState,
  useSyncExternalStore,
} from "react";

type Lang = "fa" | "en";

/** A page the person can jump to from the menu. */
export interface PaletteLink {
  href: string;
  label: string;
}

interface Option {
  kind: "ask" | "link";
  label: string;
  value: string;
  typed?: boolean;
}

const OPEN = "resana:command-menu";

/** Opens the command menu from anywhere on the page (the top-bar field uses it). */
export function openCommandMenu(): void {
  window.dispatchEvent(new Event(OPEN));
}

const SUGGESTIONS: Record<string, Record<Lang, string[]>> = {
  kadr: {
    en: [
      "How is our hiring pipeline doing this week?",
      "Who applied this week, and who is waiting for a decision?",
      "Open a senior backend developer role in Tehran and publish it on our careers site",
    ],
    fa: [
      "وضعیت فرایند استخدام این هفته چطور است؟",
      "این هفته چه کسانی درخواست داده‌اند و چه کسانی منتظر تصمیم‌اند؟",
      "یک آگهی برنامه‌نویس ارشد بک‌اند در تهران باز کن و در سایت فرصت‌های شغلی منتشرش کن",
    ],
  },
  pazira: {
    en: [
      "Who starts this month? Show their onboarding status",
      "What is still missing before our new hires' first day?",
      "What does our handbook say about the first day?",
    ],
    fa: [
      "چه کسانی این ماه شروع می‌کنند؟ وضعیتشان چیست؟",
      "قبل از روز اول نیروهای جدید چه چیزهایی هنوز کم است؟",
      "دفترچه‌ی کارکنان درباره‌ی روز اول چه می‌گوید؟",
    ],
  },
  moaref: {
    en: [
      "Which open jobs could use employee referrals?",
      "Get me my referral link for our open backend role",
      "Which referrals have been waiting more than a week?",
    ],
    fa: [
      "کدام آگهی‌های باز به معرفی کارکنان نیاز دارند؟",
      "لینک معرفی من را برای آگهی باز بک‌اند بده",
      "کدام معرفی‌ها بیش از یک هفته منتظر مانده‌اند؟",
    ],
  },
  fori: {
    en: [
      "How are our branches' funnels this week?",
      "Which branches have free interview slots this week?",
      "Open 3 part-time barista roles at our Tajrish branch and publish them",
    ],
    fa: [
      "این هفته استخدام شعبه‌ها چطور پیش رفته؟",
      "کدام شعبه‌ها این هفته نوبت خالی مصاحبه دارند؟",
      "سه آگهی پاره‌وقت باریستا در شعبه‌ی تجریش بساز و منتشرش کن",
    ],
  },
  ahanroba: {
    en: [
      "Find senior Go developers in Tehran in our talent bank",
      "Which talent pools have gone quiet in the last 30 days?",
      "Who replied that they are interested in our last campaign?",
    ],
    fa: [
      "در بانک استعداد ما برنامه‌نویس ارشد Go در تهران پیدا کن",
      "کدام فهرست‌های استعداد در ۳۰ روز گذشته بی‌تغییر مانده‌اند؟",
      "چه کسانی به کمپین آخر ما پاسخ «علاقه‌مندم» داده‌اند؟",
    ],
  },
  niroo: {
    en: [
      "What is waiting for my approval?",
      "How is my open hire going, and who is on the shortlist?",
      "Which candidates finished the chat this week?",
    ],
    fa: [
      "چه چیزهایی منتظر تأیید من است؟",
      "استخدام باز من چطور پیش می‌رود و چه کسانی در فهرست کوتاه‌اند؟",
      "این هفته کدام کاندیدها گفت‌وگو را کامل کرده‌اند؟",
    ],
  },
};

const FALLBACK: Record<Lang, string[]> = {
  en: [
    "How is our hiring pipeline doing this week?",
    "Which open jobs need more candidates?",
    "Who starts this month? Show their onboarding status",
  ],
  fa: [
    "وضعیت فرایند استخدام این هفته چطور است؟",
    "کدام آگهی‌های باز به کاندید بیشتری نیاز دارند؟",
    "چه کسانی این ماه شروع می‌کنند؟ وضعیتشان چیست؟",
  ],
};

/** Questions that fit the page the person is on; the general ones above cover everything else. */
const ROUTES: Record<string, { match: RegExp; en: string[]; fa: string[] }[]> = {
  pazira: [
    {
      match: /^\/new-hires/,
      en: [
        "Who starts in the next two weeks, and is anything still missing?",
        "Which new hires are at risk before their first day?",
        "Draft a welcome message for our next starter",
      ],
      fa: [
        "در دو هفته‌ی آینده چه کسانی شروع می‌کنند و چه چیزی هنوز کم است؟",
        "کدام نیروهای جدید قبل از روز اول در خطرند؟",
        "برای نفر بعدی که شروع می‌کند پیام خوشامد بنویس",
      ],
    },
    {
      match: /^\/calendar/,
      en: [
        "What is on the onboarding calendar this week?",
        "Who has a first day next week, and who is their buddy?",
        "Which tasks are due before Thursday?",
      ],
      fa: [
        "این هفته در تقویم شروع به کار چه خبر است؟",
        "هفته‌ی آینده روز اول چه کسانی است و همراهشان کیست؟",
        "کدام کارها تا قبل از پنجشنبه مهلت دارند؟",
      ],
    },
    {
      match: /^\/(tasks|drafts)/,
      en: [
        "Which of my onboarding tasks are overdue?",
        "What should I do first today?",
        "Which new hire is still waiting for equipment?",
      ],
      fa: [
        "کدام کارهای من برای نیروهای جدید عقب افتاده‌اند؟",
        "امروز اول چه کاری انجام بدهم؟",
        "کدام نیروی جدید هنوز منتظر تجهیزات است؟",
      ],
    },
    {
      match: /^\/(signatures|templates|letters|onboarding-templates)/,
      en: [
        "Which contracts are still waiting for a signature?",
        "Prepare a contract draft for our next hire",
        "What does our contract template say about probation?",
      ],
      fa: [
        "کدام قراردادها هنوز منتظر امضا هستند؟",
        "برای استخدام بعدی پیش‌نویس قرارداد آماده کن",
        "قالب قرارداد ما درباره‌ی دوره‌ی آزمایشی چه می‌گوید؟",
      ],
    },
    {
      match: /^\/probation/,
      en: [
        "Whose probation review is coming up this month?",
        "Summarise the check-ins of people in probation",
        "Who has not had a 30-day check-in yet?",
      ],
      fa: [
        "ارزیابی دوره‌ی آزمایشی چه کسانی این ماه است؟",
        "گفت‌وگوهای دوره‌ای افراد در دوره‌ی آزمایشی را خلاصه کن",
        "چه کسی هنوز گفت‌وگوی سی‌روزه نداشته است؟",
      ],
    },
    {
      match: /^\/reports/,
      en: [
        "How long does onboarding take us, from offer to first day?",
        "Where do new hires get stuck most often?",
        "How many people passed probation this quarter?",
      ],
      fa: [
        "از پیشنهاد تا روز اول چقدر طول می‌کشد؟",
        "نیروهای جدید بیشتر کجا گیر می‌کنند؟",
        "این فصل چند نفر دوره‌ی آزمایشی را گذراندند؟",
      ],
    },
  ],
  moaref: [
    {
      match: /^\/(referrals|review|appeals)/,
      en: [
        "Which referrals have waited more than a week for a decision?",
        "Summarise this week's new referrals",
        "Which referred candidates reached the interview stage?",
      ],
      fa: [
        "کدام معرفی‌ها بیش از یک هفته منتظر تصمیم مانده‌اند؟",
        "معرفی‌های جدید  این هفته را خلاصه کن",
        "کدام معرفی‌شده‌ها به مرحله‌ی مصاحبه رسیده‌اند؟",
      ],
    },
    {
      match: /^\/(rewards|payroll)/,
      en: [
        "Which rewards are due this month, and for whom?",
        "How much will referral rewards cost us this quarter?",
        "Which rewards are on hold, and why?",
      ],
      fa: [
        "این ماه کدام پاداش‌ها سررسید دارند و برای چه کسانی؟",
        "پاداش‌های معرفی این فصل چقدر هزینه دارد؟",
        "کدام پاداش‌ها متوقف مانده‌اند و چرا؟",
      ],
    },
    {
      match: /^\/(programs|jobs|campaigns)/,
      en: [
        "Which open jobs could use an internal referral campaign?",
        "Draft a campaign message for our backend role",
        "Which program terms should we look at again?",
      ],
      fa: [
        "کدام آگهی‌های باز به کمپین معرفی داخلی نیاز دارند؟",
        "برای آگهی بک‌اند پیام کمپین بنویس",
        "کدام شرایط برنامه را باید دوباره نگاه کنیم؟",
      ],
    },
    {
      match: /^\/members/,
      en: [
        "Who are our most active referrers this quarter?",
        "Which teams have never referred anyone?",
        "Who should we thank this month?",
      ],
      fa: [
        "فعال‌ترین معرف‌های این فصل چه کسانی‌اند؟",
        "کدام تیم‌ها تا حالا کسی را معرفی نکرده‌اند؟",
        "این ماه از چه کسانی باید تشکر کنیم؟",
      ],
    },
    {
      match: /^\/reports/,
      en: [
        "How do referred hires compare with other sources?",
        "Where does our referral funnel lose people?",
        "What does one referred hire cost us?",
      ],
      fa: [
        "استخدام‌های معرفی‌شده در برابر منابع دیگر چطورند؟",
        "معرفی‌شده‌ها بیشتر در کدام مرحله کنار می‌روند؟",
        "هر استخدام با معرفی چقدر برای ما هزینه دارد؟",
      ],
    },
  ],
  fori: [
    {
      match: /^\/(today|staffing)/,
      en: [
        "Which branches are short of staff this week?",
        "Who is booked for interviews today, and who has not confirmed?",
        "Which shifts still have open slots?",
      ],
      fa: [
        "این هفته کدام شعبه‌ها کمبود نیرو دارند؟",
        "امروز چه کسانی نوبت مصاحبه دارند و چه کسی تأیید نکرده است؟",
        "کدام شیفت‌ها هنوز جای خالی دارند؟",
      ],
    },
    {
      match: /^\/(applications|inbox|tasks)/,
      en: [
        "Which applicants are ready for an offer?",
        "Who has waited longest for an answer?",
        "Shortlist the best applicants for our cashier role",
      ],
      fa: [
        "کدام متقاضیان آماده‌ی دریافت پیشنهادند؟",
        "چه کسی از همه بیشتر منتظر جواب مانده؟",
        "بهترین متقاضیان آگهی صندوق‌دار را فهرست کن",
      ],
    },
    {
      match: /^\/offers/,
      en: [
        "Which offers have not been answered yet?",
        "Prepare offers for the applicants we approved today",
        "Who turned down an offer this month, and why?",
      ],
      fa: [
        "کدام پیشنهادها هنوز پاسخ نگرفته‌اند؟",
        "برای متقاضیانی که امروز تأیید شدند پیشنهاد آماده کن",
        "این ماه چه کسانی پیشنهاد را رد کردند و چرا؟",
      ],
    },
    {
      match: /^\/requisitions/,
      en: [
        "Which requisitions are behind on hiring?",
        "Open three part-time barista roles at our Tajrish branch",
        "Which roles do we fill fastest?",
      ],
      fa: [
        "کدام درخواست‌های نیرو از برنامه عقب‌اند؟",
        "سه آگهی پاره‌وقت باریستا در شعبه‌ی تجریش بساز",
        "برای کدام شغل‌ها سریع‌تر نیرو پیدا می‌کنیم؟",
      ],
    },
    {
      match: /^\/branches/,
      en: [
        "How is each branch's hiring funnel this week?",
        "Which branch has the most no-shows?",
        "Which branches have free interview slots?",
      ],
      fa: [
        "این هفته استخدام هر شعبه چطور پیش رفته؟",
        "کدام شعبه بیشترین غیبت در مصاحبه را دارد؟",
        "کدام شعبه‌ها نوبت خالی مصاحبه دارند؟",
      ],
    },
    {
      match: /^\/reports/,
      en: [
        "How long do we take to fill a role, by branch?",
        "Where do applicants drop out?",
        "How many no-shows did we have this month?",
      ],
      fa: [
        "پیدا کردن نیرو برای هر شغل در هر شعبه چقدر طول می‌کشد؟",
        "متقاضیان بیشتر در کدام مرحله کنار می‌روند؟",
        "این ماه چند غیبت در مصاحبه داشتیم؟",
      ],
    },
  ],
};

/** Copilot questions for a page of a product: the page's own when it has them, else the general ones. */
export function suggestionsFor(product: string, lang: Lang, pathname = "/"): string[] {
  const route = (ROUTES[product] ?? []).find((entry) => entry.match.test(pathname));
  return route ? route[lang] : (SUGGESTIONS[product] ?? FALLBACK)[lang];
}

const TEXT: Record<Lang, Record<string, string>> = {
  en: {
    title: "Command menu",
    field: "Jump to a page…",
    fieldAsk: "Ask Copilot or jump to a page…",
    fieldShort: "Jump to…",
    fieldAskShort: "Ask Copilot…",
    askLead: "Ask Copilot",
    suggests: "Copilot suggests",
    brief: "Brief me on this page",
    placeholder: "Type a page name…",
    placeholderAsk: "Ask about your hiring, or type a page name…",
    ask: "Ask Resana Copilot",
    goto: "Go to",
    empty: "Nothing matches. Try another word.",
    move: "to move",
    run: "to choose",
    close: "to close",
    note: "Copilot works across your products with your permissions",
  },
  fa: {
    title: "جست‌وجو و دستیار",
    field: "رفتن به یک صفحه…",
    fieldAsk: "از دستیار بپرسید یا نام صفحه را بنویسید…",
    fieldShort: "برو به…",
    fieldAskShort: "از دستیار بپرسید…",
    askLead: "از دستیار بپرسید",
    suggests: "پیشنهاد دستیار",
    brief: "خلاصه‌ی این صفحه",
    placeholder: "نام صفحه را بنویسید…",
    placeholderAsk: "درباره‌ی استخدام بپرسید یا نام صفحه را بنویسید…",
    ask: "از دستیار رسانا بپرسید",
    goto: "برو به",
    empty: "چیزی پیدا نشد. کلمه‌ی دیگری را امتحان کنید.",
    move: "جابه‌جایی",
    run: "انتخاب",
    close: "بستن",
    note: "دستیار با دسترسی شما در همه‌ی محصولات کار می‌کند",
  },
};

const CSS = `
.rcp,.rcp-field,.rcp-compact{--rcp-surface:var(--surface,#fff);--rcp-surface-2:var(--surface-2,var(--raised,#f3f2ef));--rcp-fg:var(--fg,#0b1020);--rcp-muted:var(--muted,#5b6275);--rcp-line:var(--line,rgba(11,16,32,.08));--rcp-line-strong:var(--line-strong,rgba(11,16,32,.14));--rcp-ring:var(--ring,var(--accent,#0284c7));--rcp-ai:#6d28d9}
[data-theme="dark"] .rcp,[data-theme="dark"] .rcp-field,[data-theme="dark"] .rcp-compact{--rcp-surface:var(--surface,#12151f);--rcp-surface-2:var(--surface-2,var(--raised,#181c28));--rcp-fg:var(--fg,#f4f2ec);--rcp-muted:var(--muted,#9aa3b8);--rcp-line:var(--line,rgba(255,255,255,.07));--rcp-line-strong:var(--line-strong,rgba(255,255,255,.12));--rcp-ai:#c4b5fd}
.rcp-field{display:inline-flex;align-items:center;gap:10px;height:36px;width:min(380px,100%);padding-block:0;padding-inline:12px 7px;border-radius:10px;border:1px solid var(--rcp-line);background:var(--rcp-surface-2);color:var(--rcp-muted);font:inherit;font-size:14px;line-height:1;text-align:start;cursor:pointer;transition:border-color .15s ease-out,color .15s ease-out}
.rcp-field:hover{border-color:var(--rcp-line-strong);color:var(--rcp-fg)}
.rcp-field-text{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.rcp-field.rcp-ask{height:40px;width:min(560px,100%);border-radius:12px;border:1.5px solid transparent;background:linear-gradient(var(--rcp-surface),var(--rcp-surface)) padding-box,linear-gradient(90deg,#ff9a4d,#ff5c47,#8b5cf6,#38bdf8,#ff9a4d) border-box;background-size:100% 100%,200% 100%;animation:ai-flow 8s linear infinite}
@media (prefers-reduced-motion:reduce){.rcp-field.rcp-ask{animation:none}}
.rcp-ask .rcp-field-text{display:flex;align-items:baseline;gap:6px}
.rcp-ask-lead{flex:none;font-weight:600;color:var(--rcp-fg)}
.rcp-ask .ai-ticker{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.rcp-strip{display:grid;gap:8px;padding:8px 16px;border-bottom:1px solid var(--line,rgba(11,16,32,.09))}
.rcp-strip[data-inline=true]{grid-template-columns:repeat(2,minmax(0,1fr))}
.rcp-options{display:grid;grid-column:1/-1;gap:8px;grid-template-columns:minmax(0,1fr)}
.rcp-strip[data-inline=true] .rcp-options[data-expanded=false]{display:none}
.rcp-chip{display:inline-flex;min-width:0;min-height:44px;align-items:center;justify-content:center;gap:6px;padding:4px 10px;border-radius:8px;border:1px solid var(--line,rgba(11,16,32,.09));background:transparent;color:var(--fg,#0b1020);font:inherit;font-size:12px;line-height:1.5;text-decoration:none;text-wrap:balance;overflow-wrap:anywhere;cursor:pointer;transition:border-color .15s,color .15s}
.rcp-chip-ai{background:var(--surface,#fff);font-weight:600}
.rcp-toggle[aria-expanded=true] svg{transform:rotate(180deg)}
.rcp-chip:hover{border-color:currentColor}
.rcp-chip:focus-visible{outline:2px solid currentColor;outline-offset:2px}
@media (min-width:640px){.rcp-strip{padding-inline:24px}}
@media (min-width:1024px){
  .rcp-strip{padding-inline:32px}
  .rcp-strip[data-inline=true]{grid-template-columns:max-content minmax(0,1fr)}
  .rcp-toggle{display:none}
  .rcp-options,.rcp-strip[data-inline=true] .rcp-options[data-expanded=false]{display:grid;grid-column:auto;grid-template-columns:none;grid-auto-flow:column;grid-auto-columns:1fr}
}
.rcp-compact{display:none;width:44px;height:44px;flex:none;align-items:center;justify-content:center;padding:0;border:0;border-radius:10px;background:transparent;color:var(--rcp-muted);cursor:pointer;transition:background-color .15s ease-out,color .15s ease-out}
.rcp-compact:hover{background:var(--rcp-surface-2);color:var(--rcp-fg)}
.rcp-field:focus-visible,.rcp-compact:focus-visible{outline:2px solid var(--rcp-ring);outline-offset:2px}
.rcp-spark{width:16px;height:16px;flex:none;color:var(--rcp-ai)}
.rcp-glyph{width:16px;height:16px;flex:none}
.rcp-compact .rcp-spark,.rcp-compact .rcp-glyph{width:20px;height:20px}
.rcp-kbd{display:inline-flex;align-items:center;height:22px;padding:0 6px;border-radius:6px;border:1px solid var(--rcp-line);background:var(--rcp-surface);color:var(--rcp-muted);font:inherit;font-size:11px;font-weight:500;white-space:nowrap;direction:ltr;unicode-bidi:isolate}
.rcp-scrim{position:fixed;inset:0;z-index:70;display:grid;place-items:start center;padding:14vh 16px 16px;background:rgba(11,16,32,.32);animation:rcp-fade .16s ease-out both}
.rcp-panel{width:min(640px,100%);overflow:hidden;border-radius:14px;border:1px solid var(--rcp-line-strong);background:var(--rcp-surface);color:var(--rcp-fg);box-shadow:0 0 0 1px rgba(11,16,32,.04),0 24px 64px -16px rgba(11,16,32,.35);animation:rcp-pop .16s ease-out both}
.rcp-dismiss{display:grid;place-items:center;min-width:44px;height:44px;color:var(--rcp-muted);background:transparent;border:0;border-radius:8px;cursor:pointer}
.rcp-dismiss:is(:hover,:focus-visible){color:var(--rcp-fg);background:var(--rcp-surface-2);outline:2px solid currentColor}
.rcp-input-row{display:flex;align-items:center;gap:10px;padding:6px 12px;border-bottom:1px solid var(--rcp-line)}
.rcp-input{flex:1;min-width:0;border:0;outline:0;background:transparent;color:inherit;font:inherit;font-size:16px;line-height:1.6}
.rcp-input::placeholder{color:var(--rcp-muted)}
.rcp-body{max-height:min(56vh,440px);overflow-y:auto;padding-bottom:8px}
.rcp-label{margin:0;padding:12px 16px 6px;font-size:12px;font-weight:600;color:var(--rcp-muted)}
.rcp-list{list-style:none;margin:0;padding:0 8px}
.rcp-option{display:flex;align-items:center;gap:12px;width:100%;padding:9px 10px;border:0;border-radius:8px;background:transparent;color:inherit;font:inherit;font-size:14px;line-height:1.6;text-align:start;cursor:pointer}
.rcp-option[aria-selected="true"]{background:var(--rcp-surface-2)}
.rcp-option .rcp-icon{width:16px;height:16px;flex:none;color:var(--rcp-muted)}
.rcp-option[data-kind="ask"][aria-selected="true"] .rcp-icon{color:var(--rcp-ai)}
.rcp-panel[dir="rtl"] .rcp-option[data-kind="link"] .rcp-icon{transform:scaleX(-1)}
.rcp-option .rcp-text{flex:1;min-width:0}
.rcp-option .rcp-enter{visibility:hidden;color:var(--rcp-muted);font-size:12px}
.rcp-option[aria-selected="true"] .rcp-enter{visibility:visible}
.rcp-empty{margin:0;padding:22px 16px 14px;color:var(--rcp-muted);font-size:14px;text-align:center}
.rcp-foot{display:flex;align-items:center;gap:14px;padding:10px 16px;border-top:1px solid var(--rcp-line);color:var(--rcp-muted);font-size:12px}
.rcp-foot span{display:inline-flex;align-items:center;gap:6px;flex:none;white-space:nowrap}
.rcp-foot .rcp-kbd{background:var(--rcp-surface-2)}
.rcp-foot .rcp-note{display:block;flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;text-align:end}
.rcp-sr{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}
@keyframes rcp-fade{from{opacity:0}}
@keyframes rcp-pop{from{opacity:0;transform:scale(.98)}}
@media (max-width:639px){.rcp-compact{display:inline-flex}}
@media (max-width:768px){.rcp-foot .rcp-note{display:none}.rcp-scrim{padding-top:8vh}}
@media (prefers-reduced-motion:reduce){.rcp-scrim,.rcp-panel{animation:none}.rcp-field,.rcp-compact{transition:none}}
`;

function Glyph({ className, d }: { className: string; d: string[] }) {
  return (
    <svg
      className={className}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.75"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      {d.map((path) => (
        <path key={path} d={path} />
      ))}
    </svg>
  );
}

const SPARK = [
  "M12 3l1.9 5.1L19 10l-5.1 1.9L12 17l-1.9-5.1L5 10l5.1-1.9z",
  "M19 15l.8 2.2L22 18l-2.2.8L19 21l-.8-2.2L16 18l2.2-.8z",
];
const SEARCH = ["M11 19a8 8 0 1 0 0-16 8 8 0 0 0 0 16z", "M21 21l-4.3-4.3"];
const PAGE = ["M5 12h14", "M13 6l6 6-6 6"];

const still = () => () => {};

/** "⌘K" on Apple keyboards and "Ctrl K" everywhere else, without a hydration mismatch. */
function useShortcut(): string {
  return useSyncExternalStore(
    still,
    () => (/Mac|iPhone|iPad/.test(navigator.platform) ? "⌘K" : "Ctrl K"),
    () => "⌘K",
  );
}

/** The name Copilot goes by in the navigation. */
export function copilotLabel(locale: string): string {
  return locale === "fa" ? "دستیار رسانا" : "Resana Copilot";
}

const ASK = "resana:copilot-ask";

/** Hands a question (or "brief me on this page") to the Copilot dock that is open beside the work. */
export function handOver(detail: { goal?: string; brief?: boolean }): void {
  window.dispatchEvent(new CustomEvent(ASK, { detail }));
}

export function copilotHref(url: string, product: string, lang: Lang, _goal: string): string {
  const query = new URLSearchParams({ from: product, lang });
  return `${url}?${query}`;
}

/**
 * The command field in the top bar or the sidebar. It looks like a search box and opens the
 * command menu; `short` fits a narrow sidebar, and on phones (`compact`) it is one icon button.
 */
export function CommandField({
  locale,
  copilot,
  compact = false,
  short = false,
  product,
  pathname = "/",
}: {
  locale: string;
  copilot: boolean;
  compact?: boolean;
  short?: boolean;
  /** With a product, the field leads with "Ask Copilot" and cycles through questions for the page. */
  product?: string;
  pathname?: string;
}) {
  const lang: Lang = locale === "fa" ? "fa" : "en";
  const text = TEXT[lang];
  const shortcut = useShortcut();
  const label = copilot ? text.fieldAsk : text.field;
  const shown = short ? (copilot ? text.fieldAskShort : text.fieldShort) : label;
  const icon =
    copilot && !compact ? (
      <Glyph className="rcp-spark ai-spark" d={SPARK} />
    ) : (
      <Glyph className="rcp-glyph" d={SEARCH} />
    );
  const prompts = copilot && product && !short ? suggestionsFor(product, lang, pathname) : [];
  const [tick, setTick] = useState(0);
  const cycling = prompts.length > 1;

  useEffect(() => {
    if (!cycling || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const timer = window.setInterval(() => setTick((value) => value + 1), 4200);
    return () => window.clearInterval(timer);
  }, [cycling]);

  if (compact) {
    return (
      <button type="button" className="rcp-compact" onClick={openCommandMenu} aria-haspopup="dialog" aria-label={label}>
        {icon}
      </button>
    );
  }
  if (prompts.length) {
    return (
      <button
        type="button"
        className="rcp-field rcp-ask"
        onClick={openCommandMenu}
        aria-haspopup="dialog"
        aria-label={label}
      >
        {icon}
        <span className="rcp-field-text">
          <span className="rcp-ask-lead">{text.askLead}</span>
          <span key={tick} className="ai-ticker">
            {prompts[tick % prompts.length]}
          </span>
        </span>
        <kbd className="rcp-kbd">{shortcut}</kbd>
      </button>
    );
  }
  return (
    <button type="button" className="rcp-field" onClick={openCommandMenu} aria-haspopup="dialog" aria-label={label}>
      {icon}
      <span className="rcp-field-text">{shown}</span>
      <kbd className="rcp-kbd">{shortcut}</kbd>
    </button>
  );
}

/** Copilot's questions for the current page, one click from asking; sits under the top bar. */
export function CopilotStrip({
  url,
  product,
  locale,
  pathname = "/",
  inPlace = false,
}: {
  url: string;
  product: string;
  locale: string;
  pathname?: string;
  /** With the Copilot dock on the page, a chip asks there instead of opening Core in a new tab. */
  inPlace?: boolean;
}) {
  const lang: Lang = locale === "fa" ? "fa" : "en";
  const text = TEXT[lang];
  const id = useId();
  const button = useRef<HTMLButtonElement>(null);
  const [expanded, setExpanded] = useState(false);
  return (
    <nav
      aria-label={text.suggests}
      className="rcp-strip"
      data-slot="assistant-prompts"
      data-inline={inPlace}
      onKeyDown={(event) => {
        if (event.key === "Escape" && expanded && button.current?.offsetWidth) {
          setExpanded(false);
          button.current.focus();
        }
      }}
    >
      {inPlace ? (
        <>
          <button type="button" className="rcp-chip rcp-chip-ai" onClick={() => handOver({ brief: true })}>
            <Glyph className="rcp-glyph" d={SPARK} />
            {text.brief}
          </button>
          <button
            type="button"
            className="rcp-chip rcp-toggle"
            data-slot="prompt-toggle"
            aria-expanded={expanded}
            aria-controls={id}
            ref={button}
            onClick={() => setExpanded((value) => !value)}
          >
            {text.suggests}
            <Glyph className="rcp-glyph" d={["M6 9l6 6 6-6"]} />
          </button>
        </>
      ) : null}
      <div className="rcp-options" id={id} data-expanded={expanded}>
        {suggestionsFor(product, lang, pathname).map((goal) =>
          inPlace ? (
            <button key={goal} type="button" className="rcp-chip" onClick={() => handOver({ goal })}>
              {goal}
            </button>
          ) : (
            <a
              key={goal}
              className="rcp-chip"
              href={copilotHref(url, product, lang, goal)}
              target="_blank"
              rel="noopener noreferrer"
            >
              {goal}
            </a>
          ),
        )}
      </div>
    </nav>
  );
}

/**
 * One menu behind ⌘K / Ctrl+K on every screen: jump to a page, and, on the Resana Hire Stack
 * (`url` is Core's copilot), hand a question to Resana Copilot, the stack's AI agent that works
 * across all the hiring products with the person's permissions.
 */
export function CommandPalette({
  url,
  product,
  locale,
  links = [],
  onNavigate,
  nonce,
  pathname = "/",
  inPlace = false,
}: {
  url?: string | null;
  product: string;
  locale: string;
  /** With the Copilot dock on the page, a question is asked there instead of in a new tab. */
  inPlace?: boolean;
  /** The page the person is on, so the questions offered fit it. */
  pathname?: string;
  links?: PaletteLink[];
  onNavigate?: (href: string) => void;
  nonce?: string;
}) {
  const lang: Lang = locale === "fa" ? "fa" : "en";
  const rtl = lang === "fa";
  const text = TEXT[lang];
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [active, setActive] = useState(0);
  const input = useRef<HTMLInputElement>(null);
  const opener = useRef<HTMLElement | null>(null);
  const dismiss = useRef<HTMLButtonElement>(null);
  const titleId = useId();
  const listId = useId();
  const typed = query.trim();

  const groups = useMemo(() => {
    const needle = typed.toLocaleLowerCase(lang);
    const seen = new Set<string>();
    const pages: Option[] = links
      .filter((link) => !seen.has(link.href) && seen.add(link.href))
      .filter((link) => !needle || link.label.toLocaleLowerCase(lang).includes(needle))
      .slice(0, typed ? 6 : 9)
      .map((link) => ({ kind: "link", label: link.label, value: link.href }));
    const asks: Option[] = !url
      ? []
      : typed
        ? [{ kind: "ask", label: typed, value: typed, typed: true }]
        : suggestionsFor(product, lang, pathname).map((goal) => ({ kind: "ask", label: goal, value: goal }));
    const ordered = typed
      ? [
          { key: "goto", label: text.goto, items: pages },
          { key: "ask", label: text.ask, items: asks },
        ]
      : [
          { key: "ask", label: text.ask, items: asks },
          { key: "goto", label: text.goto, items: pages },
        ];
    let offset = 0;
    return ordered
      .filter((group) => group.items.length > 0)
      .map((group) => {
        const placed = { ...group, offset };
        offset += group.items.length;
        return placed;
      });
  }, [links, url, product, lang, typed, text, pathname]);
  const options = useMemo(() => groups.flatMap((group) => group.items), [groups]);

  const close = useCallback(() => {
    setOpen(false);
    setQuery("");
    opener.current?.focus();
    opener.current = null;
  }, []);

  const show = useCallback(() => {
    opener.current = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    setActive(0);
    setOpen(true);
  }, []);

  const choose = useCallback(
    (option: Option | undefined) => {
      if (!option) return;
      if (option.kind === "ask" && url && inPlace) {
        close();
        handOver({ goal: option.value });
        return;
      }
      if (option.kind === "ask" && url) {
        window.open(copilotHref(url, product, lang, option.value), "_blank", "noopener");
      } else if (option.kind === "link") {
        if (onNavigate) onNavigate(option.value);
        else window.location.assign(option.value);
      }
      close();
    },
    [url, product, lang, onNavigate, close, inPlace],
  );

  useEffect(() => {
    const onKey = (event: globalThis.KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        if (open) close();
        else show();
      } else if (event.key === "Escape" && open) {
        close();
      }
    };
    window.addEventListener("keydown", onKey);
    window.addEventListener(OPEN, show);
    return () => {
      window.removeEventListener("keydown", onKey);
      window.removeEventListener(OPEN, show);
    };
  }, [open, close, show]);

  useEffect(() => {
    if (open) input.current?.focus();
  }, [open]);

  useEffect(() => {
    if (open) document.getElementById(`${listId}-${active}`)?.scrollIntoView?.({ block: "nearest" });
  }, [open, active, listId]);

  const onInputKey = (event: KeyboardEvent<HTMLInputElement>) => {
    if (event.key === "ArrowDown" && options.length) {
      event.preventDefault();
      setActive((index) => (index + 1) % options.length);
    } else if (event.key === "ArrowUp" && options.length) {
      event.preventDefault();
      setActive((index) => (index - 1 + options.length) % options.length);
    } else if (event.key === "Enter") {
      event.preventDefault();
      choose(options[Math.min(active, options.length - 1)]);
    } else if (event.key === "Tab") {
      event.preventDefault();
      dismiss.current?.focus();
    }
  };

  return (
    <div className="rcp">
      <style nonce={nonce}>{CSS}</style>
      {open ? (
        <div
          className="rcp-scrim"
          role="presentation"
          onMouseDown={(event) => event.target === event.currentTarget && close()}
        >
          <div
            className="rcp-panel"
            role="dialog"
            aria-modal="true"
            aria-labelledby={titleId}
            dir={rtl ? "rtl" : "ltr"}
          >
            <h2 id={titleId} className="rcp-sr">
              {text.title}
            </h2>
            <div className="rcp-input-row">
              {url ? <Glyph className="rcp-spark" d={SPARK} /> : <Glyph className="rcp-glyph" d={SEARCH} />}
              <input
                ref={input}
                className="rcp-input"
                role="combobox"
                aria-expanded="true"
                aria-autocomplete="list"
                value={query}
                onChange={(event) => {
                  setQuery(event.target.value);
                  setActive(0);
                }}
                onKeyDown={onInputKey}
                placeholder={url ? text.placeholderAsk : text.placeholder}
                aria-label={url ? text.placeholderAsk : text.placeholder}
                aria-controls={listId}
                aria-activedescendant={options.length ? `${listId}-${active}` : undefined}
                maxLength={2000}
                dir="auto"
              />
              <button
                type="button"
                className="rcp-dismiss"
                aria-label={rtl ? "بستن جست‌وجو" : "Close search"}
                ref={dismiss}
                onClick={close}
                onKeyDown={(event) => {
                  if (event.key === "Tab") {
                    event.preventDefault();
                    input.current?.focus();
                  }
                }}
              >
                <svg
                  width="18"
                  height="18"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="1.75"
                  aria-hidden
                >
                  <path d="m6 6 12 12M18 6 6 18" />
                </svg>
              </button>
            </div>
            <div className="rcp-body" id={listId} role="listbox" aria-label={text.title}>
              {options.length === 0 ? <p className="rcp-empty">{text.empty}</p> : null}
              {groups.map((group) => (
                <div key={group.key} role="group" aria-label={group.label}>
                  <p className="rcp-label" aria-hidden="true">
                    {group.label}
                  </p>
                  <ul className="rcp-list" role="presentation">
                    {group.items.map((option, position) => {
                      const index = group.offset + position;
                      return (
                        <li key={`${option.kind}-${option.value}`} role="presentation">
                          <button
                            type="button"
                            role="option"
                            tabIndex={-1}
                            id={`${listId}-${index}`}
                            aria-selected={index === active}
                            data-kind={option.kind}
                            className="rcp-option"
                            onMouseEnter={() => setActive(index)}
                            onClick={() => choose(option)}
                          >
                            <Glyph className="rcp-icon" d={option.kind === "ask" ? SPARK : PAGE} />
                            <span className="rcp-text" dir="auto">
                              {option.label}
                            </span>
                            <span className="rcp-enter" aria-hidden="true">
                              <CornerDownLeft size={15} aria-hidden />
                            </span>
                          </button>
                        </li>
                      );
                    })}
                  </ul>
                </div>
              ))}
            </div>
            <div className="rcp-foot">
              <span>
                <kbd className="rcp-kbd">
                  <ArrowUpDown size={14} aria-hidden />
                  <span className="sr-only">↑↓</span>
                </kbd>
                {text.move}
              </span>
              <span>
                <kbd className="rcp-kbd">
                  <CornerDownLeft size={14} aria-hidden />
                  <span className="sr-only">Enter</span>
                </kbd>
                {text.run}
              </span>
              <span>
                <kbd className="rcp-kbd">Esc</kbd>
                {text.close}
              </span>
              {url ? <span className="rcp-note">{text.note}</span> : null}
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
}

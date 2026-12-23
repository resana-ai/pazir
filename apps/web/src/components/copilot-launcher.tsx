import { buttonVariants } from "@resana/ui/button";
import { IconTile } from "@resana/ui/icon-tile";
import { ArrowUpRight, Sparkles } from "lucide-react";
import { assistantHref } from "@/lib/copilot-link";

const TEXT = {
  en: {
    title: "Resana Copilot",
    note: "See who starts soon and what is still missing. You review each step in Core before it runs.",
    open: "Ask Copilot",
  },
  fa: {
    title: "دستیار رسانا",
    note: "ببینید چه کسانی به‌زودی شروع می‌کنند و چه چیزی کم است. هر مرحله را پیش از اجرا در هسته مرور می‌کنید.",
    open: "از دستیار بپرس",
  },
};

/** Opens Core's assistant. Nothing runs from here: Core shows each step first. */
export function CopilotLauncher({ base, org, locale }: { base: string; org: string; locale: string }) {
  const href = assistantHref(base, org, locale);
  if (!href) return null;
  const t = TEXT[locale === "fa" ? "fa" : "en"];
  return (
    <section aria-labelledby="copilot-launcher" className="ai-ring mb-6 rounded-card p-5">
      <div className="flex flex-wrap items-start gap-3">
        <IconTile tone="ai">
          <Sparkles aria-hidden />
        </IconTile>
        <div className="min-w-0 flex-1 basis-64">
          <h2 id="copilot-launcher" className="eyebrow text-ai-fg">
            {t.title}
          </h2>
          <p className="mt-1 text-pretty text-sm leading-relaxed">{t.note}</p>
        </div>
        <a
          href={href}
          target="_blank"
          rel="noopener noreferrer"
          referrerPolicy="no-referrer"
          className={buttonVariants({ variant: "ai", size: "sm" })}
        >
          {t.open}
          <ArrowUpRight size={15} aria-hidden />
        </a>
      </div>
    </section>
  );
}

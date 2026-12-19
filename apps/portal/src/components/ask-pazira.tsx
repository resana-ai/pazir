"use client";

import { Badge } from "@resana/ui/badge";
import { Button } from "@resana/ui/button";
import { Card, CardContent } from "@resana/ui/card";
import { Textarea } from "@resana/ui/input";
import { BookOpen, Send, Sparkles } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useState, useTransition } from "react";
import { askPazira } from "@/lib/actions";

interface Answer {
  answer: string | null;
  found: boolean;
  ai: boolean;
  sources: { id: string; title: string }[];
  passages: { title: string; text: string }[];
}

/**
 * The new hire asks in their own words, in Persian or English; the answer comes only from the
 * company handbook HR wrote, always with its sources. When no model answers, the closest
 * handbook passages are shown as they are — nothing is invented.
 */
export function AskPazira({ suggestions }: { suggestions: string[] }) {
  const t = useTranslations("ask");
  const locale = useLocale() === "en" ? "en" : "fa";
  const [question, setQuestion] = useState("");
  const [asked, setAsked] = useState<string | null>(null);
  const [answer, setAnswer] = useState<Answer | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [pending, start] = useTransition();

  const ask = (text: string) => {
    const trimmed = text.trim();
    if (trimmed.length < 3) return;
    setQuestion(trimmed);
    setProblem(null);
    start(async () => {
      const result = await askPazira(trimmed, locale);
      setAsked(trimmed);
      if (result.ok) setAnswer(result.data as unknown as Answer);
      else setProblem(result.message ?? t("error"));
    });
  };

  return (
    <div className="grid gap-4">
      <form
        className="grid gap-2"
        onSubmit={(event) => {
          event.preventDefault();
          ask(question);
        }}
      >
        <Textarea
          name="question"
          value={question}
          onChange={(event) => setQuestion(event.target.value)}
          placeholder={t("placeholder")}
          maxLength={500}
          rows={3}
          aria-label={t("placeholder")}
        />
        <div className="flex flex-wrap items-center justify-between gap-2">
          <p className="text-xs text-muted">{t("privacy")}</p>
          <Button type="submit" disabled={pending || question.trim().length < 3}>
            <Send aria-hidden /> {pending ? t("thinking") : t("submit")}
          </Button>
        </div>
      </form>

      {!asked ? (
        <div className="flex flex-wrap gap-2" aria-label={t("tryAsking")}>
          {suggestions.map((suggestion) => (
            <Button key={suggestion} type="button" variant="outline" size="sm" onClick={() => ask(suggestion)}>
              {suggestion}
            </Button>
          ))}
        </div>
      ) : null}

      {problem ? (
        <p role="alert" className="text-sm text-danger-fg">
          {problem}
        </p>
      ) : null}

      {answer && asked ? (
        <Card aria-live="polite">
          <CardContent className="grid gap-3 pt-6">
            <div className="flex items-center gap-2">
              <p className="font-semibold">{asked}</p>
              {answer.ai ? (
                <Badge tone="ai">
                  <Sparkles aria-hidden /> {t("aiBadge")}
                </Badge>
              ) : null}
            </div>
            {answer.answer ? <p className="text-sm leading-7 whitespace-pre-line">{answer.answer}</p> : null}
            {!answer.answer && answer.passages.length ? (
              <div className="grid gap-2">
                <p className="text-xs text-muted">{t("closest")}</p>
                {answer.passages.map((passage) => (
                  <blockquote key={passage.title} className="border-s-2 border-line-strong ps-3 text-sm leading-7">
                    <p className="font-medium">{passage.title}</p>
                    <p>{passage.text}</p>
                  </blockquote>
                ))}
              </div>
            ) : null}
            {!answer.answer && !answer.passages.length ? <p className="text-sm text-muted">{t("notFound")}</p> : null}
            {answer.ai && !answer.found ? <p className="text-xs text-muted">{t("askHr")}</p> : null}
            {answer.sources.length ? (
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-xs text-muted">{t("sources")}</span>
                {answer.sources.map((source) => (
                  <Badge key={source.id} tone="outline">
                    <BookOpen aria-hidden /> {source.title}
                  </Badge>
                ))}
              </div>
            ) : null}
          </CardContent>
        </Card>
      ) : null}
    </div>
  );
}

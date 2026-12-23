"use client";

import { Badge } from "@resana/ui/badge";
import { Button } from "@resana/ui/button";
import { Card, CardContent } from "@resana/ui/card";
import { Field } from "@resana/ui/field";
import { Input, Textarea } from "@resana/ui/input";
import { BookOpen, Pencil, Sparkles, Trash2, X } from "lucide-react";
import { useTranslations } from "next-intl";
import { useState, useTransition } from "react";
import { FormError, useActionForm } from "@/components/form-kit";
import { deleteArticle, saveArticle } from "@/lib/actions";

export interface Article {
  id: string;
  title: string;
  body: string;
  updated_at: string;
}

function ArticleForm({ article, onDone }: { article?: Article; onDone?: () => void }) {
  const t = useTranslations("handbook");
  const common = useTranslations("common");
  const { state, submit, pending } = useActionForm(saveArticle, t("saved"), onDone);
  return (
    <form action={submit} className="grid gap-3">
      <FormError state={state} />
      {article ? <input type="hidden" name="id" value={article.id} /> : null}
      <Field label={t("articleTitle")}>
        <Input name="title" defaultValue={article?.title ?? ""} minLength={2} maxLength={200} required />
      </Field>
      <Field label={t("articleBody")} hint={t("articleBodyHint")}>
        <Textarea name="body" rows={6} defaultValue={article?.body ?? ""} minLength={10} maxLength={20000} required />
      </Field>
      <div className="flex justify-end gap-2">
        {onDone ? (
          <Button type="button" variant="ghost" onClick={onDone}>
            <X aria-hidden />
            {common("cancel")}
          </Button>
        ) : null}
        <Button type="submit" loading={pending}>
          {common("save")}
        </Button>
      </div>
    </form>
  );
}

/**
 * The company handbook behind Ask Pazira. Each article is indexed in Resana Core's vector store,
 * so new hires find it by meaning — in Persian or English — and every answer cites it.
 */
export function Handbook({ articles }: { articles: Article[] }) {
  const t = useTranslations("handbook");
  const [editing, setEditing] = useState<string | null>(null);
  const [pending, start] = useTransition();
  return (
    <div className="grid max-w-3xl gap-4">
      <Card>
        <CardContent className="grid gap-3 pt-6">
          <div className="flex items-center gap-2">
            <Badge tone="ai">
              <Sparkles aria-hidden /> {t("badge")}
            </Badge>
            <p className="text-sm text-muted">{t("hint")}</p>
          </div>
          <ArticleForm />
        </CardContent>
      </Card>
      {articles.length === 0 ? <p className="text-sm text-muted">{t("empty")}</p> : null}
      {articles.map((article) => (
        <Card key={article.id}>
          <CardContent className="grid gap-2 pt-6">
            {editing === article.id ? (
              <ArticleForm article={article} onDone={() => setEditing(null)} />
            ) : (
              <>
                <div className="flex items-start justify-between gap-3">
                  <p className="flex items-center gap-2 font-semibold">
                    <BookOpen aria-hidden className="size-4 text-muted" /> {article.title}
                  </p>
                  <div className="flex gap-1">
                    <Button size="sm" variant="ghost" onClick={() => setEditing(article.id)}>
                      <Pencil aria-hidden />
                      {t("edit")}
                    </Button>
                    <Button
                      size="sm"
                      variant="ghost"
                      aria-label={t("delete", { title: article.title })}
                      disabled={pending}
                      onClick={() => start(async () => void (await deleteArticle(article.id)))}
                    >
                      <Trash2 aria-hidden />
                    </Button>
                  </div>
                </div>
                <p className="line-clamp-3 text-sm leading-7 whitespace-pre-line text-muted">{article.body}</p>
              </>
            )}
          </CardContent>
        </Card>
      ))}
    </div>
  );
}

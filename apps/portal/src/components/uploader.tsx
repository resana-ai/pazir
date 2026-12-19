"use client";

import { Alert } from "@resana/ui/alert";
import { Button } from "@resana/ui/button";
import { FileDrop } from "@resana/ui/file-drop";
import { toast } from "@resana/ui/toast";
import { useLocale, useTranslations } from "next-intl";
import { useRef, useState, useTransition } from "react";
import type { ActionResult } from "@/lib/action-result";
import { ACCEPT, MAX_BYTES, missingChunks } from "@/lib/chunks";
import { compressPhoto, formatBytes } from "@/lib/compress";
import { BASE_PATH } from "@/lib/constants";

/**
 * Resumable upload of one document: the API hands out an upload with a chunk size, the phone sends
 * the missing chunks (through the portal, which adds the token) and asks the API to assemble,
 * scan and encrypt the file. A dropped connection resumes from the chunks the API already has.
 * A large photo is shrunk on the phone first (never a PDF); the chunks are of the shrunk file.
 * The page binds the upload to its document.
 */
export function Uploader({
  startUpload,
  completeUpload,
}: {
  startUpload: (filename: string, contentType: string, size: number) => Promise<ActionResult>;
  completeUpload: (uploadId: string) => Promise<ActionResult>;
}) {
  const t = useTranslations("documents");
  const common = useTranslations("common");
  const locale = useLocale() as "fa" | "en";
  const [file, setFile] = useState<File | null>(null);
  const [shrunk, setShrunk] = useState<{ from: number; to: number } | null>(null);
  const [preparing, setPreparing] = useState(false);
  const [progress, setProgress] = useState<number | undefined>();
  const [problem, setProblem] = useState<string | null>(null);
  const [pending, start] = useTransition();
  const picks = useRef(0);

  /** Shrinks a photo before anything is sent; the latest pick wins if one is still being shrunk. */
  const choose = async (picked: File | null) => {
    const pick = ++picks.current;
    setProblem(null);
    setShrunk(null);
    setProgress(undefined);
    if (!picked) {
      setFile(null);
      setPreparing(false);
      return;
    }
    setPreparing(true);
    const ready = await compressPhoto(picked);
    if (pick !== picks.current) return;
    setPreparing(false);
    if (ready.size > MAX_BYTES) {
      setFile(null);
      setProblem(t("tooBig"));
      return;
    }
    if (ready !== picked) setShrunk({ from: picked.size, to: ready.size });
    setFile(ready);
  };

  const send = () =>
    start(async () => {
      if (!file) return;
      setProblem(null);
      const started = await startUpload(file.name, file.type || "application/octet-stream", file.size);
      const upload = started.data as
        { upload_id?: string; chunk_size?: number; chunks_total?: number; received?: number[] } | undefined;
      if (!started.ok || !upload?.upload_id || !upload.chunk_size || !upload.chunks_total) {
        setProblem(started.message ?? common("unknownError"));
        return;
      }
      const todo = missingChunks(upload.chunks_total, upload.received ?? []);
      let done = upload.chunks_total - todo.length;
      for (const index of todo) {
        const body = file.slice(index * upload.chunk_size, (index + 1) * upload.chunk_size);
        const response = await fetch(`${BASE_PATH}/api/uploads/${upload.upload_id}/chunks/${index}`, {
          method: "PUT",
          body,
        });
        if (!response.ok) {
          setProblem(common("unknownError"));
          return;
        }
        done += 1;
        setProgress(Math.round((done / upload.chunks_total) * 100));
      }
      const finished = await completeUpload(upload.upload_id);
      if (!finished.ok) {
        setProblem(finished.message ?? common("unknownError"));
        return;
      }
      toast({ title: t("uploaded"), tone: "success" });
      setFile(null);
      setShrunk(null);
      setProgress(undefined);
    });

  return (
    <div className="grid gap-3">
      <FileDrop
        accept={ACCEPT}
        value={file}
        onChange={(picked) => void choose(picked)}
        onReject={(reason) => setProblem(reason === "size" ? t("tooBig") : t("wrongType"))}
        label={t("choose")}
        hint={t("hint")}
        progress={progress}
        disabled={pending || preparing}
      />
      {preparing ? (
        <p role="status" className="text-sm text-muted">
          {t("preparing")}
        </p>
      ) : null}
      {shrunk && file ? (
        <p className="text-xs text-muted">
          {t("shrunk", { from: formatBytes(shrunk.from, locale), to: formatBytes(shrunk.to, locale) })}
        </p>
      ) : null}
      {problem ? (
        <Alert tone="danger" role="alert">
          {problem}
        </Alert>
      ) : null}
      {file ? (
        <Button block onClick={send} loading={pending}>
          {progress !== undefined ? t("uploading", { value: progress }) : t("upload")}
        </Button>
      ) : null}
    </div>
  );
}

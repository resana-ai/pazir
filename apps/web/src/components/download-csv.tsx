"use client";

import { Button } from "@resana/ui/button";
import { FileDown } from "lucide-react";
import { downloadText, toCsv } from "@/lib/csv";

/** The table on screen as a CSV for spreadsheets (built in the browser from the page's data). */
export function DownloadCsv({ filename, rows, label }: { filename: string; rows: unknown[][]; label: string }) {
  return (
    <Button variant="outline" size="sm" onClick={() => downloadText(filename, toCsv(rows))}>
      <FileDown aria-hidden /> {label}
    </Button>
  );
}

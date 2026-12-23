import { bodyParts } from "@/lib/letters";

/**
 * A letter template's text as written, right to left (letters are written and issued in
 * Persian), with each `{{placeholder}}` shown apart as the value the API fills in.
 */
export function LetterBody({ body }: { body: string }) {
  return (
    <p dir="rtl" lang="fa" className="whitespace-pre-line text-sm leading-7">
      {bodyParts(body).map((part, index) =>
        part.placeholder ? (
          <code key={index} dir="ltr" className="num-latin rounded bg-surface-2 px-1 text-xs [unicode-bidi:isolate]">
            {part.text}
          </code>
        ) : (
          <span key={index}>{part.text}</span>
        ),
      )}
    </p>
  );
}

"use client";

import { FilePenLine, Contact, ListChecks, Pin } from "lucide-react";
import { type ReactNode } from "react";

import { ProductScene, useScene } from "@/components/product-scene";

type Step = { label: string; description: string };

export function Workflow({ steps, title, children }: { steps: Step[]; title: string; children: ReactNode }) {
  const scene = useScene();
  const icons = [FilePenLine, Contact, ListChecks];
  return (
    <section aria-label={title} className="workflow" data-active={scene.active ?? 0}>
      <div className="intro">{children}</div>
      <div className="blueprint">
        <ProductScene scene={scene} />
      </div>
      <div className="tour" id="workflow">
        {steps.map(({ label, description }, index) => {
          const Icon = scene.pinned === index ? Pin : icons[index];
          return (
            <button type="button" key={label} {...scene.bindings(index)} data-highlight={(scene.active ?? 0) === index}>
              <span aria-hidden className="step-number">
                {Icon && <Icon size={19} />}
              </span>
              <span>
                <strong>{label}</strong>
                <span>{description}</span>
              </span>
            </button>
          );
        })}
      </div>
    </section>
  );
}

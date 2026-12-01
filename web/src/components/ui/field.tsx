"use client";

import * as React from "react";
import { cn } from "@/lib/utils";

interface FieldProps extends React.HTMLAttributes<HTMLDivElement> {
  label?: React.ReactNode;
  hint?: React.ReactNode;
  error?: React.ReactNode;
  required?: boolean;
}

const Field = React.forwardRef<HTMLDivElement, FieldProps>(
  ({ className, label, hint, error, required, children, ...props }, ref) => {
    return (
      <div ref={ref} className={cn("field", className)} {...props}>
        {label && (
          <label className="field-label">
            {label}
            {required && (
              <span className="field-required" aria-hidden="true">
                *
              </span>
            )}
          </label>
        )}
        <div className="field-input">{children}</div>
        {hint && <span className="field-hint">{hint}</span>}
        {error && (
          <span className="field-error" role="alert">
            {error}
          </span>
        )}
      </div>
    );
  },
);
Field.displayName = "Field";

export { Field };

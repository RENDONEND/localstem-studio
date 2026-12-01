"use client";

import * as React from "react";
import { cn } from "@/lib/utils";

interface FormCardProps extends Omit<React.HTMLAttributes<HTMLDivElement>, "title"> {
  title?: React.ReactNode;
  description?: React.ReactNode;
}

const FormCard = React.forwardRef<HTMLDivElement, FormCardProps>(
  ({ className, title, description, children, ...props }, ref) => {
    return (
      <div ref={ref} className={cn("card form-card", className)} {...props}>
        {title || description ? (
          <div className="form-card-header">
            {title && <h3 className="form-card-title">{title}</h3>}
            {description && <p className="form-card-description">{description}</p>}
          </div>
        ) : null}
        <div className="form-card-body">{children}</div>
      </div>
    );
  },
);
FormCard.displayName = "FormCard";

export { FormCard };

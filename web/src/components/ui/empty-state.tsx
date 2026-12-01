"use client";

import * as React from "react";
import { cn } from "@/lib/utils";

interface EmptyStateProps extends Omit<React.HTMLAttributes<HTMLDivElement>, "title"> {
  icon?: React.ReactNode;
  title?: React.ReactNode;
  description?: React.ReactNode;
  action?: React.ReactNode;
}

const EmptyState = React.forwardRef<HTMLDivElement, EmptyStateProps>(
  ({ className, icon, title, description, action, ...props }, ref) => {
    return (
      <div
        ref={ref}
        className={cn("empty-state flex flex-col items-center justify-center py-10 text-center", className)}
        {...props}
      >
        {icon && <div className="empty-state-icon mb-3 opacity-25">{icon}</div>}
        {title && <h2 className="empty-state-title font-semibold">{title}</h2>}
        {description && <p className="empty-state-description text-sm text-muted-foreground">{description}</p>}
        {action && <div className="empty-state-action mt-4">{action}</div>}
      </div>
    );
  },
);
EmptyState.displayName = "EmptyState";

export { EmptyState };

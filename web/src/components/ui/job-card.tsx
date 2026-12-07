"use client";

import * as React from "react";
import { cn } from "@/lib/utils";

interface JobCardProps extends Omit<React.HTMLAttributes<HTMLDivElement>, "title"> {
  title?: React.ReactNode;
  status?: React.ReactNode;
  meta?: React.ReactNode;
  children: React.ReactNode;
}

const JobCard = React.forwardRef<HTMLDivElement, JobCardProps>(
  ({ className, title, status, meta, children, ...props }, ref) => {
    return (
      <div ref={ref} className={cn("card jobcard elevated", className)} {...props}>
        <div className="jobcard-head">
          {title && (
            <span className="jobcard-title" style={{ flex: 1, minWidth: 0 }}>
              {title}
            </span>
          )}
          {status && <span className="jobcard-status">{status}</span>}
          {meta && (
            <span className="jobcard-meta mono" style={{ fontSize: "11px" }}>
              {meta}
            </span>
          )}
        </div>
        <div className="jobcard-body" style={{ marginTop: 8 }}>
          {children}
        </div>
      </div>
    );
  },
);
JobCard.displayName = "JobCard";

export { JobCard };

"use client";

import * as React from "react";
import { cn } from "@/lib/utils";

interface MetricCardProps extends React.HTMLAttributes<HTMLDivElement> {
  label: React.ReactNode;
  value: React.ReactNode;
  suffix?: React.ReactNode;
  variant?: "default" | "primary" | "success" | "warning" | "destructive";
}

const MetricCard = React.forwardRef<HTMLDivElement, MetricCardProps>(
  ({ className, label, value, suffix, variant = "default", ...props }, ref) => {
    const colorMap: Record<string, string> = {
      default: "text-muted-foreground",
      primary: "text-primary",
      success: "text-success",
      warning: "text-warning",
      destructive: "text-destructive",
    };
    return (
      <div
        ref={ref}
        className={cn("metric-card flex flex-col gap-1", variant === "default" ? "" : colorMap[variant], className)}
        {...props}
      >
        <span className="metric-card-label text-xs font-medium">{label}</span>
        <div className="metric-card-value flex items-baseline gap-1 font-semibold">
          {value}
          {suffix && <span className="metric-card-suffix text-xs font-normal opacity-80">{suffix}</span>}
        </div>
      </div>
    );
  },
);
MetricCard.displayName = "MetricCard";

export { MetricCard };

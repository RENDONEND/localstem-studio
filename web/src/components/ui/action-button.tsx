"use client";

import * as React from "react";
import { Loader2 } from "lucide-react";
import { cn } from "@/lib/utils";
import { buttonVariants } from "./button-variants";

interface ActionButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  loading?: boolean;
  loadingLabel?: string;
  size?: "sm" | "default" | "lg";
  variant?: "default" | "secondary" | "destructive" | "outline" | "ghost" | "link";
}

const ActionButton = React.forwardRef<HTMLButtonElement, ActionButtonProps>(
  ({ className, loading, loadingLabel, size, variant, children, ...props }, ref) => {
    return (
      <button
        ref={ref}
        className={cn("btn action-button", buttonVariants({ variant, size }), className)}
        disabled={loading || props.disabled}
        aria-busy={loading}
        {...props}
      >
        {loading && <Loader2 className="h-4 w-4 animate-spin mr-2" aria-hidden="true" />}
        {loading ? loadingLabel : children}
      </button>
    );
  },
);
ActionButton.displayName = "ActionButton";

export { ActionButton };

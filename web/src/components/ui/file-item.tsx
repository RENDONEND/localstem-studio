"use client";

import * as React from "react";
import { FileAudio } from "lucide-react";
import { cn } from "@/lib/utils";

interface FileItemProps extends React.HTMLAttributes<HTMLDivElement> {
  name: string;
  size?: number;
  onRemove: () => void;
  disabled?: boolean;
}

const FileItem = React.forwardRef<HTMLDivElement, FileItemProps>(
  ({ className, name, size, onRemove, disabled, ...props }, ref) => {
    const sizeMB = size ? (size / 1048576).toFixed(1) + " MB" : null;
    return (
      <div
        ref={ref}
        className={cn(
          "file-item flex items-center justify-between gap-3 px-3 py-2 rounded-md border border-input bg-background",
          className,
        )}
        {...props}
      >
        <div className="flex items-center gap-2 min-w-0">
          <FileAudio className="muted h-4 w-4 shrink-0" aria-hidden="true" />
          <div className="min-w-0">
            <div className="text-sm font-medium truncate" title={name}>
              {name}
            </div>
            {sizeMB && <div className="text-xs text-muted-foreground">{sizeMB}</div>}
          </div>
        </div>
        <button
          type="button"
          onClick={onRemove}
          disabled={disabled}
          className="file-item-remove p-1.5 rounded hover:bg-accent text-muted-foreground hover:text-destructive focus:outline-none focus:ring-2 focus:ring-ring focus:ring-offset-2 disabled:opacity-50 disabled:cursor-not-allowed"
          aria-label="Eliminar archivo"
        >
          <span className="sr-only">Eliminar archivo</span>
          <svg
            xmlns="http://www.w3.org/2000/svg"
            width="16"
            height="16"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="2"
            strokeLinecap="round"
            strokeLinejoin="round"
            aria-hidden="true"
          >
            <path d="M3 6h18" />
            <path d="M19 6v14c0 1-1 2-2 2H7c-1 0-2-1-2-2V6" />
            <path d="M8 6V4c0-1 1-2 2-2h4c1 0 2 1 2 2v2" />
          </svg>
        </button>
      </div>
    );
  },
);
FileItem.displayName = "FileItem";

export { FileItem };

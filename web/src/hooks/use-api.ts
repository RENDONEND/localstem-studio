import { useCallback } from "react";
import { useToast } from "./use-toast";

/**
 * Hook global para llamadas a la API con manejo centralizado de errores y toasts.
 * Evita repetir try/catch + toast en cada componente.
 */
export function useApi() {
  const { toast } = useToast();

  const call = useCallback(
    async <T>(fn: () => Promise<T>, opts?: { errorTitle?: string; successMsg?: string }) => {
      try {
        const result = await fn();
        if (opts?.successMsg) {
          toast({ title: opts.successMsg });
        }
        return result;
      } catch (e) {
        const message = e instanceof Error ? e.message : String(e);
        toast({
          variant: "destructive",
          title: opts?.errorTitle ?? "Error",
          description: message,
        });
        throw e;
      }
    },
    [toast],
  );

  return { call };
}

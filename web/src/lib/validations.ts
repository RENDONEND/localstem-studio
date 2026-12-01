import { z, type ZodTypeAny } from "zod";

/**
 * Esquemas de validación compartidos para formularios de la app.
 * Cada uno devuelve un objeto zod listo para usar con react-hook-form o validación manual.
 */

export const required = (message = "Este campo es obligatorio") => z.string().trim().min(1, message);

export const email = (message = "Correo inválido") => z.string().email(message);

export const positiveInt = (message = "Debe ser un número positivo") => z.coerce.number().int().positive(message);

export const range = (min: number, max: number, message = `Debe estar entre ${min} y ${max}`) =>
  z.coerce.number().min(min, message).max(max, message);

export const fileType = (accept: string, message = "Tipo de archivo no permitido") =>
  z
    .custom<File>((val) => val instanceof File, message)
    .refine(
      (file) => accept.split(",").some((ext) => file.name.toLowerCase().endsWith(ext.trim().toLowerCase())),
      message,
    );

export const fileMaxSize = (maxMB: number, message = `El archivo no puede superar los ${maxMB} MB`) =>
  z.custom<File>((val) => val instanceof File, message).refine((file) => file.size <= maxMB * 1024 * 1024, message);

/**
 * Ejecuta un esquema zod sobre un valor y devuelve { error: null } o { error: string }.
 */
export function validate<T>(
  schema: ZodTypeAny,
  value: unknown,
): { error: null; data: T } | { error: string; data: null } {
  try {
    const data = schema.parse(value) as T;
    return { error: null, data };
  } catch (e) {
    const message = e instanceof Error ? e.message : "Error de validación";
    return { error: message, data: null };
  }
}

export type FieldError = string | null;

/**
 * Minimal, zero-dependency TypeScript interfaces for Cloudflare D1 and Worker env.
 * Compatible with Cloudflare Workers runtime, OpenNext Cloudflare, and Node test adapters.
 */

export interface D1Meta {
  changed_db?: boolean;
  changes?: number;
  duration?: number;
  last_row_id?: number;
  rows_read?: number;
  rows_written?: number;
  size_after?: number;
}

export interface D1Result<T = Record<string, unknown>> {
  results: T[];
  success: boolean;
  error?: string;
  meta?: D1Meta;
}

export interface D1PreparedStatement {
  bind(...values: unknown[]): D1PreparedStatement;
  first<T = Record<string, unknown>>(colName?: string): Promise<T | null>;
  all<T = Record<string, unknown>>(): Promise<D1Result<T>>;
  run(): Promise<D1Result>;
}

export interface D1Database {
  prepare(query: string): D1PreparedStatement;
  batch?<T = unknown>(statements: D1PreparedStatement[]): Promise<D1Result<T>[]>;
  exec?(query: string): Promise<{ count: number; duration: number }>;
}

export interface CloudflareApiEnv {
  DB: D1Database;
  ATLAS_ADMIN_TOKEN?: string;
  CORS_ORIGINS?: string;
  CACHE_TTL_SECONDS?: string;
}

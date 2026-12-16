import axios, { AxiosRequestConfig } from "axios";

export const API_PREFIX = "/api";

export interface ApiErrorOptions {
  status?: number;
  detail?: unknown;
  cause?: unknown;
}

export class ApiError extends Error {
  readonly status?: number;
  readonly detail?: unknown;
  readonly cause?: unknown;

  constructor(message: string, options: ApiErrorOptions = {}) {
    super(message);
    this.name = "ApiError";
    this.status = options.status;
    this.detail = options.detail;
    this.cause = options.cause;
    Object.setPrototypeOf(this, new.target.prototype);
  }
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}

export function toApiError(
  error: unknown,
  fallbackMessage = "Request failed",
): ApiError {
  if (error instanceof ApiError) {
    return error;
  }

  if (axios.isAxiosError(error)) {
    const data = error.response?.data;
    const serverError =
      isRecord(data) && typeof data.error === "string" && data.error.trim()
        ? data.error
        : undefined;
    const serverDetail =
      isRecord(data) && typeof data.detail === "string" && data.detail.trim()
        ? data.detail
        : undefined;
    const message =
      serverError || serverDetail || error.message || fallbackMessage;

    return new ApiError(message, {
      status: error.response?.status,
      detail: isRecord(data) ? data.detail : undefined,
      cause: error,
    });
  }

  if (error instanceof Error) {
    return new ApiError(error.message || fallbackMessage, { cause: error });
  }

  return new ApiError(fallbackMessage, { cause: error });
}

function trimSlashes(segment: string): string {
  return segment.replace(/^\/+|\/+$/g, "");
}

export function buildApiPath(domain: string, resource: string): string {
  const cleanDomain = trimSlashes(domain);
  const cleanResource = trimSlashes(resource);
  if (!cleanDomain || !cleanResource) {
    throw new Error(
      `API path requires both domain and resource (got domain="${domain}", resource="${resource}")`,
    );
  }
  return `${API_PREFIX}/${cleanDomain}/${cleanResource}`;
}

export const httpClient = axios.create();

export interface DomainClient {
  readonly domain: string;
  url(resource: string): string;
  get<T>(resource: string, config?: AxiosRequestConfig): Promise<T>;
  post<T, B = unknown>(
    resource: string,
    body?: B,
    config?: AxiosRequestConfig,
  ): Promise<T>;
  put<T, B = unknown>(
    resource: string,
    body?: B,
    config?: AxiosRequestConfig,
  ): Promise<T>;
  delete<T>(resource: string, config?: AxiosRequestConfig): Promise<T>;
}

async function runRequest<T>(request: () => Promise<{ data: T }>): Promise<T> {
  try {
    const response = await request();
    return response.data;
  } catch (error: unknown) {
    const failure = toApiError(error);
    const data = axios.isAxiosError(error) ? error.response?.data : undefined;
    if (data instanceof Blob && data.type.includes("json")) {
      const body: unknown = await new Response(data).json().catch(() => null);
      if (isRecord(body) && typeof body.error === "string") {
        throw new ApiError(body.error, {
          status: failure.status,
          cause: error,
        });
      }
    }
    throw failure;
  }
}

export function createDomainClient(domain: string): DomainClient {
  const cleanDomain = trimSlashes(domain);
  if (!cleanDomain) {
    throw new Error("Domain name must be non-empty");
  }

  return {
    domain: cleanDomain,
    url: (resource: string) => buildApiPath(cleanDomain, resource),
    get: <T>(resource: string, config?: AxiosRequestConfig) =>
      runRequest(() =>
        httpClient.get<T>(buildApiPath(cleanDomain, resource), config),
      ),
    post: <T, B = unknown>(
      resource: string,
      body?: B,
      config?: AxiosRequestConfig,
    ) =>
      runRequest(() =>
        httpClient.post<T>(buildApiPath(cleanDomain, resource), body, config),
      ),
    put: <T, B = unknown>(
      resource: string,
      body?: B,
      config?: AxiosRequestConfig,
    ) =>
      runRequest(() =>
        httpClient.put<T>(buildApiPath(cleanDomain, resource), body, config),
      ),
    delete: <T>(resource: string, config?: AxiosRequestConfig) =>
      runRequest(() =>
        httpClient.delete<T>(buildApiPath(cleanDomain, resource), config),
      ),
  };
}

export async function fetchBlob(
  path: string,
  config?: AxiosRequestConfig,
): Promise<Blob> {
  return runRequest(() =>
    httpClient.get<Blob>(path, { ...config, responseType: "blob" }),
  );
}

/** Talks to Sentinel's API. The login cookie is sent by the browser and cannot be read here. */

const BASE = "/api/v1";

export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

async function send(method: string, path: string, body?: unknown): Promise<Response> {
  let response: Response;
  try {
    response = await fetch(BASE + path, {
      method,
      ...(body === undefined
        ? {}
        : { headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }),
    });
  } catch {
    throw new ApiError(0, "Sentinel cannot be reached. Check your connection and try again.");
  }
  if (!response.ok) throw new ApiError(response.status, await explain(response));
  return response;
}

/** Our own errors carry a message for people. A list of details comes from checking the input. */
async function explain(response: Response): Promise<string> {
  const reply: unknown = await response.json().catch(() => null);
  if (reply && typeof reply === "object") {
    if ("error" in reply) return (reply.error as { message: string }).message;
    if ("detail" in reply && Array.isArray(reply.detail)) {
      return reply.detail
        .map((each: { loc: unknown[]; msg: string }) => `${each.loc.at(-1)}: ${each.msg}`)
        .join(". ");
    }
  }
  if (response.status === 429) return "Too many people are signing in. Try again in a few seconds.";
  return `Sentinel answered with an error (${response.status}).`;
}

export const get = async <T>(path: string): Promise<T> => (await send("GET", path)).json();
export const getText = async (path: string): Promise<string> => (await send("GET", path)).text();
export async function post<T>(path: string, body?: unknown): Promise<T> {
  const response = await send("POST", path, body);
  return response.status === 204 ? (undefined as T) : response.json();
}

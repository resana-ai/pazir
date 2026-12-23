import "server-only";
import { loginForRequest } from "./login";
import { notFound, redirect } from "next/navigation";
import { isProblem, type Problem } from "./api/problem";

/** An API call that failed for a reason the page cannot handle; the error page shows its trace id. */
export class ApiError extends Error {
  constructor(readonly problem: Problem) {
    super(`${problem.status} ${problem.code}: ${problem.title}`);
    this.name = "ApiError";
  }
}

interface Fetched<T> {
  data?: T;
  error?: unknown;
  response: Response;
}

/** Unwraps a typed API response for a page: 401 signs in again, 404 is the not-found page. */
export async function load<T>(request: Promise<Fetched<T>>): Promise<T> {
  const { data, error, response } = await request;
  if (data !== undefined) return data;
  if (response.status === 401) redirect(await loginForRequest());
  if (response.status === 404) notFound();
  throw new ApiError(
    isProblem(error)
      ? error
      : { type: "about:blank", title: response.statusText, status: response.status, code: "unexpected" },
  );
}

/** Like {@link load} but a 403 becomes `null`, for sections a role may not see. */
export async function loadIfAllowed<T>(request: Promise<Fetched<T>>): Promise<T | null> {
  const fetched = await request;
  if (fetched.response.status === 403) return null;
  return load(Promise.resolve(fetched));
}

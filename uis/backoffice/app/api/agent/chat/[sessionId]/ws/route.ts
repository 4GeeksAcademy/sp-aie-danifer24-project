import { NextRequest } from "next/server";

/**
 * Upgrade requests must reach the API directly. Next.js route handlers cannot
 * proxy a WebSocket upgrade using fetch; the browser builds the API ws URL.
 * Keep this route module valid for Next's type checker and fail clearly if
 * someone attempts to use the HTTP route instead of the WS endpoint.
 */
export async function GET(_request: NextRequest): Promise<Response> {
  return Response.json(
    { detail: "WebSocket connections must connect directly to the API endpoint." },
    { status: 426, headers: { Upgrade: "websocket" } },
  );
}

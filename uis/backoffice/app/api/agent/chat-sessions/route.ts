import { forwardApiRequest } from "../../../../lib/api-proxy";

export async function POST(request: Request): Promise<Response> {
  return forwardApiRequest(request, "agent/chat-sessions", true);
}

import { Container } from "@cloudflare/containers";

export class QrosMcpContainer extends Container {
  defaultPort = 8080;
  requiredPorts = [8080];
  sleepAfter = "2m";
  pingEndpoint = "/healthz";
  enableInternet = false;
  envVars = {
    QROS_OFFLINE: "1",
    QROS_MONID_ALLOW_PAID_CALLS: "false",
    QROS_MONID_MAX_COST_USD: "0",
  };
}

interface Env {
  QROS_MCP_CONTAINER: DurableObjectNamespace<QrosMcpContainer>;
}

export default {
  async fetch(request: Request, env: Env): Promise<Response> {
    const path = new URL(request.url).pathname;
    if (!["/", "/healthz", "/mcp"].includes(path)) {
      return new Response("Not found", { status: 404 });
    }
    return env.QROS_MCP_CONTAINER.getByName("public-mcp").fetch(request);
  },
};

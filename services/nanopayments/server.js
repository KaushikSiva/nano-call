import express from "express";
import { createGatewayMiddleware } from "@circle-fin/x402-batching/server";
import { createThirdwebClient } from "thirdweb";
import { facilitator as createThirdwebFacilitator, settlePayment } from "thirdweb/x402";

const app = express();
const port = Number(process.env.PORT || 3000);
const apiBaseUrl = process.env.API_BASE_URL || "http://api:8000";
const apiToken = process.env.API_AUTH_TOKEN || "";
const sellerAddress = process.env.NANOPAYMENTS_SELLER_ADDRESS || "";
const circleApiKeyConfigured = Boolean(process.env.CIRCLE_TEST_API_KEY || process.env.CIRCLE_API_KEY);
const facilitatorMode = process.env.X402_FACILITATOR || "thirdweb";
const publicBaseUrl = process.env.NANOPAYMENTS_PUBLIC_BASE_URL || `http://localhost:${port}`;
const thirdwebSecretKey = process.env.THIRDWEB_SECRET_KEY || "";
const thirdwebServerWalletAddress =
  process.env.THIRDWEB_SERVER_WALLET_ADDRESS || process.env.NANOPAYMENTS_SELLER_ADDRESS || "";
const x402ChainId = Number(process.env.X402_CHAIN_ID || 5042002);

app.use(express.json());

function authHeaders() {
  return {
    Authorization: `Bearer ${apiToken}`,
    "Content-Type": "application/json",
  };
}

async function apiJson(path, init = {}) {
  const response = await fetch(`${apiBaseUrl}${path}`, {
    ...init,
    headers: {
      ...authHeaders(),
      ...(init.headers || {}),
    },
  });

  const text = await response.text();
  const payload = text ? JSON.parse(text) : {};

  if (!response.ok) {
    throw new Error(typeof payload?.detail === "string" ? payload.detail : `HTTP ${response.status}`);
  }

  return payload;
}

const gateway = sellerAddress
  ? createGatewayMiddleware({
      sellerAddress,
      networks: ["eip155:5042002"],
    })
  : null;

const thirdwebFacilitator =
  thirdwebSecretKey && thirdwebServerWalletAddress
    ? createThirdwebFacilitator({
        client: createThirdwebClient({ secretKey: thirdwebSecretKey }),
        serverWalletAddress: thirdwebServerWalletAddress,
        waitUntil: "confirmed",
      })
    : null;

app.get("/healthz", (_req, res) => {
  res.json({
    ok: true,
    facilitatorMode,
    sellerConfigured: Boolean(sellerAddress),
    circleApiKeyConfigured,
    thirdwebConfigured: Boolean(thirdwebFacilitator),
  });
});

app.get("/premium/calls/:callId/summary", async (req, res) => {
  if (facilitatorMode === "circle" && !gateway) {
    return res.status(503).json({
      detail: "NANOPAYMENTS_SELLER_ADDRESS is not configured",
    });
  }
  if (facilitatorMode === "thirdweb" && !thirdwebFacilitator) {
    return res.status(503).json({
      detail: "THIRDWEB_SECRET_KEY and THIRDWEB_SERVER_WALLET_ADDRESS must be configured for thirdweb facilitator mode",
    });
  }

  try {
    const { callId } = req.params;

    if (facilitatorMode === "circle") {
      const middleware = gateway.require("$0.01");
      let middlewareHandled = false;
      await new Promise((resolve, reject) => {
        middleware(req, res, (error) => {
          if (error) {
            reject(error);
            return;
          }
          middlewareHandled = true;
          resolve();
        });
      });
      if (!middlewareHandled || res.headersSent) {
        return;
      }
    }

    if (facilitatorMode === "thirdweb") {
      const paymentData = req.get("PAYMENT-SIGNATURE") || req.get("X-PAYMENT") || null;
      const paymentResult = await settlePayment({
        resourceUrl: `${publicBaseUrl}/premium/calls/${callId}/summary`,
        method: "GET",
        paymentData,
        payTo: thirdwebServerWalletAddress,
        network: x402ChainId,
        price: "$0.01",
        facilitator: thirdwebFacilitator,
      });

      if (paymentResult.status !== 200) {
        const headers = paymentResult.responseHeaders || {};
        for (const [key, value] of Object.entries(headers)) {
          if (typeof value === "string") {
            res.setHeader(key, value);
          }
        }
        return res.status(paymentResult.status).json(paymentResult.responseBody);
      }
    }

    const summary = await apiJson(`/v1/calls/${callId}/premium-summary`);
    const payment = req.payment || {};

    await apiJson("/v1/calls/payments", {
      method: "POST",
      body: JSON.stringify({
        call_id: callId,
        product_key: "premium_summary",
        provider: facilitatorMode === "thirdweb" ? "thirdweb" : "circle",
        provider_payment_id: payment.transaction || payment.authorization || null,
        payer_address: payment.payer || null,
        seller_address:
          facilitatorMode === "thirdweb" ? thirdwebServerWalletAddress || null : sellerAddress || null,
        network: payment.network || `eip155:${x402ChainId}`,
        amount_usdc: Number(payment.amount || 0.01),
        status: "settled",
        metadata: {
          facilitatorMode,
          ...payment,
        },
      }),
    });

    return res.json({
      paid: true,
      provider: facilitatorMode === "thirdweb" ? "thirdweb" : "circle",
      product: "premium_summary",
      settlement: {
        payer: payment.payer || null,
        amount: Number(payment.amount || 0.01),
        network: payment.network || `eip155:${x402ChainId}`,
      },
      summary,
    });
  } catch (error) {
    const message = error instanceof Error ? error.message : "Unknown premium summary error";
    return res.status(500).json({ detail: message });
  }
});

app.listen(port, () => {
  console.log(`Nanopayments seller listening on http://0.0.0.0:${port}`);
});

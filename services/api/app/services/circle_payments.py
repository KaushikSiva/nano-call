from __future__ import annotations

from datetime import date, datetime
import time
from dataclasses import dataclass
from uuid import uuid4

from app.core.config import Settings

try:
    from circle.web3 import developer_controlled_wallets, utils
except Exception:  # pragma: no cover - dependency imported at runtime
    developer_controlled_wallets = None
    utils = None


TERMINAL_TRANSACTION_STATES = {"COMPLETE", "FAILED", "CANCELLED", "DENIED"}
ARC_TESTNET_USDC = "0x3600000000000000000000000000000000000000"


@dataclass(frozen=True)
class CircleTransferResult:
    transaction_id: str
    wallet_id: str | None
    source_address: str | None
    destination_address: str
    blockchain: str
    state: str
    tx_hash: str | None
    explorer_url: str | None
    amount_usdc: float
    raw: dict


def is_circle_payment_enabled(settings: Settings) -> bool:
    api_key = settings.circle_api_key or settings.circle_test_api_key
    return bool(
        api_key
        and settings.circle_entity_secret
        and settings.nanopayments_seller_address
    )


def _require_circle_sdk() -> None:
    if developer_controlled_wallets is None or utils is None:
        raise RuntimeError("circle-developer-controlled-wallets is not installed")


def _client(settings: Settings):
    _require_circle_sdk()
    api_key = settings.circle_api_key or settings.circle_test_api_key
    if not api_key:
        raise RuntimeError("CIRCLE_API_KEY or CIRCLE_TEST_API_KEY is required")
    return utils.init_developer_controlled_wallets_client(
        api_key=api_key,
        entity_secret=settings.circle_entity_secret,
    )


def _to_dict(model: object) -> dict:
    if hasattr(model, "to_dict"):
        return model.to_dict()
    if hasattr(model, "dict"):
        return model.dict()
    return {}


def _json_safe(value):
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, dict):
        return {str(key): _json_safe(val) for key, val in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_json_safe(item) for item in value]
    return value


def _extract_wallets(response: object) -> list:
    data = getattr(response, "data", None)
    wallets = getattr(data, "wallets", None)
    return list(wallets or [])


def ensure_buyer_wallet(settings: Settings) -> tuple[str, str | None]:
    if settings.circle_buyer_wallet_address:
        return settings.circle_buyer_wallet_address, settings.circle_buyer_wallet_id

    client = _client(settings)
    wallets_api = developer_controlled_wallets.WalletsApi(client)

    seller_lookup = wallets_api.get_wallets(
        address=settings.nanopayments_seller_address,
        blockchain=settings.circle_wallet_blockchain,
    )
    seller_wallets = _extract_wallets(seller_lookup)
    if not seller_wallets:
        raise RuntimeError("Seller wallet not found in Circle wallet set")

    seller_wallet = seller_wallets[0]
    seller_wallet_dict = _to_dict(seller_wallet)
    wallet_set_id = (
        getattr(seller_wallet, "wallet_set_id", None)
        or seller_wallet_dict.get("walletSetId")
        or seller_wallet_dict.get("wallet_set_id")
    )
    if not wallet_set_id:
        raise RuntimeError("Seller wallet is missing wallet_set_id")

    existing_buyer_lookup = wallets_api.get_wallets(
        wallet_set_id=wallet_set_id,
        ref_id="voicecall-buyer",
        blockchain=settings.circle_wallet_blockchain,
    )
    existing_buyer_wallets = _extract_wallets(existing_buyer_lookup)
    if existing_buyer_wallets:
        buyer_wallet = existing_buyer_wallets[0]
        buyer_wallet_dict = _to_dict(buyer_wallet)
        return (
            getattr(buyer_wallet, "address", None) or buyer_wallet_dict.get("address"),
            getattr(buyer_wallet, "id", None) or buyer_wallet_dict.get("id"),
        )

    request = developer_controlled_wallets.CreateWalletRequest.from_dict(
        {
            "idempotencyKey": str(uuid4()),
            "walletSetId": wallet_set_id,
            "blockchains": [settings.circle_wallet_blockchain],
            "count": 1,
            "accountType": "EOA",
            "metadata": [{"name": "Voicecall Buyer", "refId": "voicecall-buyer"}],
        }
    )
    create_response = wallets_api.create_wallet(create_wallet_request=request)
    created_wallets = _extract_wallets(create_response)
    if not created_wallets:
        raise RuntimeError("Failed to create buyer wallet")

    buyer_wallet = created_wallets[0]
    buyer_wallet_dict = _to_dict(buyer_wallet)
    return (
        getattr(buyer_wallet, "address", None) or buyer_wallet_dict.get("address"),
        getattr(buyer_wallet, "id", None) or buyer_wallet_dict.get("id"),
    )


def transfer_usdc_on_arc(settings: Settings, destination_address: str, amount_usdc: float) -> CircleTransferResult:
    if not is_circle_payment_enabled(settings):
        raise RuntimeError("Circle payment config incomplete")

    client = _client(settings)
    api = developer_controlled_wallets.TransactionsApi(client)

    buyer_wallet_address, buyer_wallet_id = ensure_buyer_wallet(settings)

    request = developer_controlled_wallets.CreateTransferTransactionForDeveloperRequest.from_dict(
        {
            "walletAddress": buyer_wallet_address,
            "blockchain": settings.circle_wallet_blockchain,
            "destinationAddress": destination_address,
            "amounts": [str(amount_usdc)],
            "tokenAddress": ARC_TESTNET_USDC,
            "feeLevel": "MEDIUM",
            "idempotencyKey": str(uuid4()),
            "refId": f"voicecall-{uuid4()}",
        }
    )
    response = api.create_developer_transaction_transfer(
        create_transfer_transaction_for_developer_request=request
    )
    response_data = response.data
    transaction_id = response_data.id if response_data else None
    state = response_data.state if response_data else None
    if not transaction_id:
        raise RuntimeError("Circle transaction creation failed: no transaction id returned")

    current = None
    current_state = state
    for _ in range(40):
        poll = api.get_transaction(id=transaction_id)
        current = poll.data.transaction if poll.data else None
        current_state = getattr(current, "state", None)
        if current_state in TERMINAL_TRANSACTION_STATES:
            break
        time.sleep(3)

    if current is None:
        raise RuntimeError("Circle transaction polling failed: no transaction details returned")

    current_dict = _json_safe(_to_dict(current))
    tx_hash = getattr(current, "tx_hash", None)
    explorer_url = f"https://testnet.arcscan.app/tx/{tx_hash}" if tx_hash else None
    final_state = getattr(current, "state", None) or "UNKNOWN"

    if final_state != "COMPLETE":
        raise RuntimeError(f"Circle transaction ended in state: {final_state}")

    return CircleTransferResult(
        transaction_id=transaction_id,
        wallet_id=getattr(current, "wallet_id", None) or buyer_wallet_id,
        source_address=getattr(current, "source_address", None) or buyer_wallet_address,
        destination_address=destination_address,
        blockchain=getattr(current, "blockchain", None) or settings.circle_wallet_blockchain,
        state=final_state,
        tx_hash=tx_hash,
        explorer_url=explorer_url,
        amount_usdc=amount_usdc,
        raw=current_dict,
    )

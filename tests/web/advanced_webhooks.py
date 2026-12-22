from fastapi import APIRouter, FastAPI
from pydantic import BaseModel

app = FastAPI()


class Subscription(BaseModel):
    username: str
    monthly_fee: float
    start_date: str


@app.webhooks.post("new-subscription")
def new_subscription(body: Subscription) -> None:
    """
    When a new user subscribes to your service we'll send you a POST request with this
    data to the URL that you register for the event in the webhook.
    """


class Invoice(BaseModel):
    id: str
    customer: str


class InvoiceEvent(BaseModel):
    description: str
    paid: bool


class InvoiceEventReceived(BaseModel):
    ok: bool


invoices_callback_router = APIRouter()


@invoices_callback_router.post("{$callback_url}/invoices/{$request.body.id}", response_model=InvoiceEventReceived)
def invoice_notification(body: InvoiceEvent) -> None:
    pass


@app.post("/invoices/", callbacks=invoices_callback_router.routes)
async def create_invoice(invoice: Invoice, callback_url: str | None = None) -> dict[str, str]:
    """
    Create an invoice.

    This will (let's imagine) let the API user (some external developer) create an
    invoice.
    """
    return {"msg": f"Invoice {invoice.id} received"}


@app.get("/subscriptions/count")
async def count() -> dict[str, int]:
    return {"count": 0}

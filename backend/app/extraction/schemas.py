from datetime import date

from pydantic import BaseModel, Field


class ExtractedItem(BaseModel):
    raw_text: str = Field(
        description="The product description exactly as written in the email."
    )
    quantity: int | None = Field(
        default=None,
        ge=1,
        description="Requested quantity as a whole number. null if missing or vague.",
    )
    unit: str | None = Field(
        default=None,
        description="Unit as written, for example 'pcs' or 'boxes'. null if not stated.",
    )


class ExtractedOrder(BaseModel):
    is_order_request: bool = Field(
        description="True only if the email asks to order products. "
        "False for newsletters, questions, spam and anything else."
    )
    customer_name: str | None = Field(
        default=None, description="Company or person name from the email, if given."
    )
    delivery_date: date | None = Field(
        default=None,
        description="Requested delivery date in ISO format. null if missing or ambiguous.",
    )
    items: list[ExtractedItem] = Field(default_factory=list)
    should_flag_for_review: bool = False
    review_reason: str | None = None
from pydantic import BaseModel


class NewsletterUnsubscribeOut(BaseModel):
    unsubscribed: bool

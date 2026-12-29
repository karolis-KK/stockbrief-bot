from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, HttpUrl


class NewsArticle(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    title: str = Field(min_length=1)
    source: str = Field(min_length=1)
    url: HttpUrl
    published_at: AwareDatetime
    summary: str | None = None


class StockNews(BaseModel):
    ticker: str
    articles: list[NewsArticle]

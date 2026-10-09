from pydantic import BaseModel, ConfigDict


class CommandModel(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

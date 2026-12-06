from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class PublicConfig(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    name: str
    prototype_label: str = Field(alias="prototypeLabel")
    locale_default: str = Field(alias="localeDefault")


class WalletOut(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    id: str
    display_name: str = Field(alias="displayName")
    phone: str
    role: str
    status: str
    is_minor: bool = Field(alias="isMinor")
    balance_millimes: int = Field(alias="balanceMillimes")
    region_code: str | None = Field(alias="regionCode")
    guardian_name: str | None = Field(alias="guardianName")
    guardian_status: str | None = Field(alias="guardianStatus")
    till_millimes: int | None = Field(alias="tillMillimes")


class CampaignOut(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    name: str
    remaining_millimes: int = Field(alias="remainingMillimes")


class CashAgentOut(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    name: str
    region_code: str = Field(alias="regionCode")
    address_label: str = Field(alias="addressLabel")
    till_millimes: int | None = Field(alias="tillMillimes")


class DemoSnapshot(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    simulated: bool
    wallets: list[WalletOut]
    campaign: CampaignOut | None
    cash_agents: list[CashAgentOut] = Field(alias="cashAgents")

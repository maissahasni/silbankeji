export type WalletRow = {
  id: string;
  displayName: string;
  phone: string;
  role: string;
  status: string;
  isMinor: boolean;
  balanceMillimes: number;
  regionCode: string | null;
  guardianName: string | null;
  guardianStatus: string | null;
  tillMillimes: number | null;
};

export type CashAgentRow = {
  name: string;
  regionCode: string;
  addressLabel: string;
  tillMillimes: number | null;
};

export type DemoSnapshot = {
  simulated: boolean;
  wallets: WalletRow[];
  campaign: { name: string; remainingMillimes: number } | null;
  cashAgents: CashAgentRow[];
};

export type PublicConfig = {
  name: string;
  prototypeLabel: string;
  localeDefault: string;
};

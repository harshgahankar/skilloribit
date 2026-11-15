import { createContext } from "react";
import type { Account } from "../../api/workspace";

export const accountContext = createContext<{
  account: Account;
  onAccountChange: (account: Account | null) => void;
} | null>(null);

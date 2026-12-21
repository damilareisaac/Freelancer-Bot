ISOLATED_CURRENT = ["INR"]


class PriceAction:
    def __init__(self, price: str) -> None:
        self.is_hourly: bool = False
        self.price = price
        self.has_plus: bool = False
        (self.lower, self.upper, self.currency) = self.__preprocessed()

    @classmethod
    def from_project(cls, project: dict) -> "PriceAction":
        """Build price information from a Freelancer API project object."""
        action = cls.__new__(cls)
        budget = project.get("budget") or {}
        currency = project.get("currency") or {}

        upper = budget.get("maximum")
        if upper is None:
            upper = budget.get("minimum")
        lower = budget.get("minimum")
        if lower is None:
            lower = upper

        action.is_hourly = str(project.get("type", "")).lower() == "hourly"
        action.has_plus = False
        action.lower = int(float(lower or 0))
        action.upper = int(float(upper or 0))
        action.currency = str(currency.get("code") or "")
        symbol = str(currency.get("sign") or "")
        suffix = " per hour" if action.is_hourly else ""
        action.price = f"{symbol}{action.lower} - {symbol}{action.upper} {action.currency}{suffix}".strip()
        return action

    def __preprocessed(self):
        if "per hour" in self.price:
            self.price: str = self.price.replace("per hour", "").strip()
            self.is_hourly = True
        self.price = self.price.replace(",", "")[1:].strip()
        if "+" in self.price:
            self.has_plus = True
            self.price = self.price.replace("+", "")
            left = 0
            right = self.price
        else:
            left, right = self.price.split("–")
        upper, currency = right.strip().split(" ")
        lower = int(float(left))
        upper = int(float(upper))
        return lower, upper, currency

    def get_currency(self) -> str:
        return self.currency

    def get_amount(self) -> int:
        return self.upper

    def get_timeline(self) -> str:
        period: int = int(self.upper / 60)
        if period < 1:
            return "1"
        if 30 < period < 60:
            return "30"
        if period > 100:
            return "100"
        return str(period)

    def is_fit_for_bid(self) -> bool:
        least_amount: int = 150
        if self.is_hourly:
            least_amount = 20
        currency_allowed: bool = self.currency not in ISOLATED_CURRENT
        fit = currency_allowed and self.upper >= least_amount
        return fit

// One thing a real account holds, with the way to an order for it.

import type { ReactNode } from "react";
import { Button, ListRow } from "../design";
import { openOrder, type HoldingOrders } from "../holdingOrder";

export function HoldingRow({ name, subtitle, right, rightSub, orders }: { name: string; subtitle: ReactNode; right: ReactNode; rightSub?: ReactNode; orders: HoldingOrders | null }) {
  return (
    <div className="flex flex-wrap items-center justify-end gap-x-4">
      <div className="min-w-0 flex-1 basis-64">
        <ListRow ticker={name} title={name} subtitle={subtitle} right={right} rightSub={rightSub} />
      </div>
      {orders && (
        <div className="flex gap-2 pb-3 sm:pb-0">
          <Button size="sm" variant="secondary" ariaLabel={`Buy more ${name}`} onClick={() => openOrder(orders.buy)}>
            Buy more
          </Button>
          {orders.sell && (
            <Button size="sm" variant="secondary" ariaLabel={`Sell ${name}`} onClick={() => openOrder(orders.sell!)}>
              Sell
            </Button>
          )}
        </div>
      )}
    </div>
  );
}

/** Said once under a list in which something can be bought here but not sold. */
export function SellNote({ orders }: { orders: readonly (HoldingOrders | null)[] }) {
  if (!orders.some((o) => o && !o.sell)) return null;
  return <p className="mt-2 text-[13px] leading-relaxed text-faint">Chartaurus sells what you bought with it. Anything else you sell at your exchange or broker.</p>;
}

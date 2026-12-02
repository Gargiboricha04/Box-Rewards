# Assumptions

| Decision | Reason |
| --- | --- |
| A sealed box contains one private code. The first account to enter it gets credit. | Access to the sealed package is the available evidence of purchase. For this pilot, codes can be gifted and a leaked code can be claimed by whoever gets it first. |
| A valid box adds 10 points. Points do not expire and cannot be transferred. | A single earning rule keeps the program easy to explain and demo. |
| One factory operates the program. The `owner` account comes from environment configuration. | One operator is enough for the assignment. Registration is reserved for customers. |
| Customers use usernames and passwords. | The program needs a persistent account but no shipping or contact details. Password recovery is outside the pilot. |
| The owner controls availability and prices. A reward request captures the name and price at redemption. | The catalog can change without rewriting earlier requests. There are no inventory counts, refunds, or automatic fulfillment. |
| Rewards are picked up at the factory. A customer shows their signed-in redemption screen with the matching number and username. | Staff can check the collection queue without collecting an address. The owner marks collection after handing over the item. |
| Customers can see all pending redemptions and their latest 30 collections. The owner dashboard shows all pending requests and totals. | These views cover open work and give the owner a quick picture of program use. |
| The owner issues up to 100 codes at once and saves the print list when shown. | The app stores only digests, so the original batch cannot be recovered. The factory keeps the print list private. |
| The app runs as a small pilot on one machine using SQLite. | A single database file is enough for a local or single-instance deployment. Back up a live database using SQLite's backup facilities. |
| Rate limits count attempts in fixed UTC hour windows. | This keeps throttling persistent between app restarts. The direct client IP is used, so customers sharing an IP also share its ceiling. |

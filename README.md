# coinkurd-data

Heavy public data files of [entekhab.net](https://entekhab.net/), published at `https://data.entekhab.net/`:
older price candles (`data/ohlc`, `data/fxo`) and the pictures of the posts (`data/deepimg`, `data/postimg`).

Nothing is edited here. The files come from [omidmokri/coinkurd](https://github.com/omidmokri/coinkurd) twice a day
(`.github/workflows/publish.yml`), and `/manifest.json` lists every published file with its checksum.

## The open candle bank: `/bank/`

Candles of every coin that trades on [Hyperliquid](https://hyperliquid.xyz/) (perpetual contracts, in dollars), made by
`bank.py` from the single trades of its blockchain, which Amazon publishes as open data:

> AWS Public Blockchain Data, https://registry.opendata.aws/aws-public-blockchain
> (licence: https://github.com/aws-samples/digital-assets-examples/blob/main/LICENSE)

1 hour and 4 hours from 2025-05-25; days and weeks from 2023-05-20, where the days before 2025-05-26 come from the
contract's mark price and carry no volume. `/bank/index.json` lists the coins, the layout is described in `bank.py`.
New hours are added about four times a day, when the source brings them (`bank.yml`): the bank is one to eight hours
behind the market. The files live on the branch
`bank`, one commit without history. No exchange's own candles are in it, and neither Hyperliquid nor Amazon endorses it.
Reuse of `/bank/` is free under the source's own licence, also commercially.

Author: Omid Dabbaghchi Mokri. The rest: free to reuse with credit and a link to the source, not for commercial use:
see `LICENSE-CONTENT.txt`. Prices are copied from Binance's and Dukascopy's public data, which keep their own terms.

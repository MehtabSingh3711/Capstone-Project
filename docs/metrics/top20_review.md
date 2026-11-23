# Wallet scoring review

Generated from `data/exports/flagged_wallets.csv` by `python -m src.model.apply`.

Scores are 0–100; Ethereum scores are uncalibrated checkpoint sigmoid outputs scaled by 100 and TRON scores are evidence tiers. The Ethereum model is XBlock phishing-trained, not a generic fraud detector. TRON context rules do not establish wrongdoing.

## Top flagged wallets by chain

| Chain | Wallet | Score | Reason |
|---|---|---:|---|
| tron | `TUyo1Kfnnjr2iMQdZxLWPX1U8Xiy1Wz5z5` | 100.000 | Direct current known-bad list match (anchor); not a model prediction |
| tron | `TXhf9nU9bjo1j9z5qEesHdr6gtdndfnA4T` | 100.000 | Direct current known-bad list match (anchor); not a model prediction |
| tron | `TXka5xc6mEkcoVXR7F2TFDKernyLt3XyW4` | 100.000 | Direct current known-bad list match (anchor); not a model prediction |
| tron | `TXmrnVgsqCMJncYHTXchuJ5z111BXSj4g3` | 100.000 | Direct current known-bad list match (anchor); not a model prediction |
| tron | `TXoVNrqm11FFVKcF1vEND64gibVkr1HwAR` | 100.000 | Direct current known-bad list match (anchor); not a model prediction |
| tron | `TXtH3iUipk6DZnYNu3kgjDsnSSLHLz8ZZU` | 100.000 | Direct current known-bad list match (anchor); not a model prediction |
| tron | `TXw4d7BseHBn6sneMUzm4nEdfPVjuJGEH9` | 100.000 | Direct current known-bad list match (anchor); not a model prediction |
| tron | `TYAiWf2KhXrGuWxmCPaJgC6zNYwFuKtioi` | 100.000 | Direct current known-bad list match (anchor); not a model prediction |
| tron | `TYDUutYN4YLKUPeT7TG27Yyqw6kNVLq9QZ` | 100.000 | Direct current known-bad list match (anchor); not a model prediction |
| tron | `TYVveapkRkm5RHcDNPU9QnPk8N5RdsS4iY` | 100.000 | Direct current known-bad list match (anchor); not a model prediction |
| tron | `TYZKYK2fbvw3EAPES2daFvoV4DqPna43Jd` | 100.000 | Direct current known-bad list match (anchor); not a model prediction |
| tron | `TYeQD2VddTZ9NkFkAnT9DD8cUGetGUQZB2` | 100.000 | Direct current known-bad list match (anchor); not a model prediction |
| tron | `TYkE8VwX1SGHM3Q2CA29nka5U2F2khKAj5` | 100.000 | Direct current known-bad list match (anchor); not a model prediction |
| tron | `TYq3iRujcBELXX89i9JY32UmLxcyZAJe7E` | 100.000 | Direct current known-bad list match (anchor); not a model prediction |
| tron | `TYvR9x3Dqx39s9rooaSAHwVwF8psBrcFBV` | 100.000 | Direct current known-bad list match (anchor); not a model prediction |
| tron | `TYvjt4ZKfsipHjA52nzgjUjDBF622SLCih` | 100.000 | Direct current known-bad list match (anchor); not a model prediction |
| tron | `TA82wQ77kb9DieW4C8q7C4KwMfnCzfziqN` | 100.000 | Direct current known-bad list match (anchor); not a model prediction |
| tron | `TAQPzv9941nVuTj4ng2vd6L11Re57r42pW` | 100.000 | Direct current known-bad list match (anchor); not a model prediction |
| tron | `TASWbk6X1wiTku5TMmMQYqYFvshVEtfJy8` | 100.000 | Direct current known-bad list match (anchor); not a model prediction |
| tron | `TAYhjpL8pPs8T84FSM329nffQpc6jD8GBM` | 100.000 | Direct current known-bad list match (anchor); not a model prediction |
| ethereum | `0x9a8aa546b5d63bf28fddb55f381162c1316de411` | 99.995 | XBlock Ethereum RGCN uncalibrated score; current role labels and cached-transfer graph context; not generic fraud detection |
| ethereum | `0x7eb28b2f14a59789ec4c782a5dd957f9c8f33f6b` | 99.964 | XBlock Ethereum RGCN uncalibrated score; current role labels and cached-transfer graph context; not generic fraud detection |
| ethereum | `0x6eef09b526d883f98762a7005fabd2c800dfca44` | 96.522 | XBlock Ethereum RGCN uncalibrated score; current role labels and cached-transfer graph context; not generic fraud detection |
| ethereum | `0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48` | 91.517 | XBlock Ethereum RGCN uncalibrated score; current role labels and cached-transfer graph context; not generic fraud detection |
| ethereum | `0xdfaa75323fb721e5f29d43859390f62cc4b600b8` | 87.652 | XBlock Ethereum RGCN uncalibrated score; current role labels and cached-transfer graph context; not generic fraud detection |
| ethereum | `0x2419feb9b83d13a9f228ddfa1ef42987ffcf1eb4` | 84.120 | XBlock Ethereum RGCN uncalibrated score; current role labels and cached-transfer graph context; not generic fraud detection |
| ethereum | `0xb47e3cd837ddf8e4c57f05d70ab865de6e193bbb` | 77.335 | XBlock Ethereum RGCN uncalibrated score; current role labels and cached-transfer graph context; not generic fraud detection |
| ethereum | `0x6104f6684f4f966e4b81cdf9a6b4836052cda456` | 76.674 | XBlock Ethereum RGCN uncalibrated score; current role labels and cached-transfer graph context; not generic fraud detection |
| ethereum | `0x9797dc4a66b0291ab324ff885fb61c845b95fb20` | 75.361 | XBlock Ethereum RGCN uncalibrated score; current role labels and cached-transfer graph context; not generic fraud detection |
| ethereum | `0xd07dc4262bcdbf85190c01c996b4c06a461d2430` | 74.885 | XBlock Ethereum RGCN uncalibrated score; current role labels and cached-transfer graph context; not generic fraud detection |
| ethereum | `0x9b11aa03c726923d770f9b2d5e7b57dbce003ce4` | 72.291 | XBlock Ethereum RGCN uncalibrated score; current role labels and cached-transfer graph context; not generic fraud detection |
| ethereum | `0x6635efbb877bdb525fa860c89015e0ced93262a4` | 68.058 | XBlock Ethereum RGCN uncalibrated score; current role labels and cached-transfer graph context; not generic fraud detection |
| ethereum | `0xa2b861e6ee5a2f1b00bb5a3f43b46455f344037f` | 65.611 | XBlock Ethereum RGCN uncalibrated score; current role labels and cached-transfer graph context; not generic fraud detection |
| ethereum | `0x8881562783028f5c1bcb985d2283d5e170d88888` | 64.087 | XBlock Ethereum RGCN uncalibrated score; current role labels and cached-transfer graph context; not generic fraud detection |
| ethereum | `0x82f8050542bb63f3e87cefa88342cc9a8347e27a` | 61.265 | XBlock Ethereum RGCN uncalibrated score; current role labels and cached-transfer graph context; not generic fraud detection |
| ethereum | `0x0ba0450a795589a44cd2250a36bfe263db1ba7df` | 59.906 | XBlock Ethereum RGCN uncalibrated score; current role labels and cached-transfer graph context; not generic fraud detection |
| ethereum | `0x3a092686fec7ed313659f4caac0a43a39f4fb616` | 56.428 | XBlock Ethereum RGCN uncalibrated score; current role labels and cached-transfer graph context; not generic fraud detection |
| ethereum | `0x4f7542f54fb28ce27f017d2b40d524bd0f33e30c` | 56.399 | XBlock Ethereum RGCN uncalibrated score; current role labels and cached-transfer graph context; not generic fraud detection |
| ethereum | `0x4d4a9f7e428e1c464654b48a6beae832ed40c0e4` | 52.500 | XBlock Ethereum RGCN uncalibrated score; current role labels and cached-transfer graph context; not generic fraud detection |
| ethereum | `0xcda72070e455bb31c7690a170224ce43623d0b6f` | 49.474 | XBlock Ethereum RGCN uncalibrated score; current role labels and cached-transfer graph context; not generic fraud detection |

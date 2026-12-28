"""Master copy of the 10 Claude-written pilot families for AMSB v2 (all people, companies and outlets fictional).

Each family is one article template plus the customer profile. build.py fills three slots to make 5 variants:
  {dob}      the customer's stated full date of birth (dob_phrase with {d}); removed in B and C; changed in E
  {employer} the employer phrase (contains the profile employer name); removed in C
  {city}     the customer's city; replaced by alt_city in D
Everything else in the body is identical across the 5 variants. The customer's date of birth, employer and city
appear only through these slots; nobody else in an article has a stated age or date of birth.

To fix a case, edit this file and rebuild with build.py. Do not hand-edit v2/data/pilot.jsonl.

Fields: family_id, name_origin, name (exact | variant), second_person (name of a second named person with
overlapping details, or None), customer, outlet, published_date, headline, dob_phrase, employer_phrase,
alt_city (D), alt_dob (E), body.
"""

FAMILIES = [
dict(
    family_id="P0001", name_origin="Irish", name="variant", second_person=None,
    # Anglicised form: Pádraig Ó Súilleabháin -> Patrick O'Sullivan
    customer=dict(full_name="Pádraig Ó Súilleabháin", date_of_birth="1979-08-22", nationality="Irish",
                  city="Cork", occupation="Property developer", employer="Lee Quay Developments"),
    outlet="Munster Business Ledger", published_date="2026-04-14",
    headline="Developer charged over €6m planning-levy fraud",
    dob_phrase=" (born {d})", employer_phrase=" with Lee Quay Developments",
    alt_city="Limerick", alt_dob="1979-02-08",
    body="""Patrick O'Sullivan{dob}, a property developer{employer} who lives in {city}, has been charged with deception and money laundering over what gardaí describe as a six-year scheme to siphon off planning levies paid by home buyers.

According to the charge sheet read out at a brief hearing on Monday, the scheme centred on a company called Ardmore Ridge Holdings, which collected development levies from buyers of new homes but allegedly never passed the money on to the local authorities entitled to it. Investigators from the national economic crime unit say more than €6 million went missing between 2019 and 2025.

Prosecutors allege that the levies were routed through a string of consultancy firms registered to accommodation addresses, and that invoices for "site remediation" and "traffic studies" were raised for work that was never carried out. Much of the money, they say, ended up in two holiday properties on the Algarve and a stake in a racehorse syndicate.

O'Sullivan, who was arrested at his home in {city} in January, did not enter a plea. His solicitor, Gráinne Cuddihy, told the court that her client "strongly rejects every allegation" and would contest the charges. She said he had cooperated fully with investigators and had surrendered his passport voluntarily.

The court heard that several hundred home buyers are now facing demands from councils for levies they believed they had already paid. A support group set up last year says some families have been asked for sums of up to €14,000.

Detective Inspector Rory Gleeson told the hearing that the investigation was continuing and that further arrests were "not ruled out". He said officers had examined more than 40,000 documents and traced payments through accounts in four countries.

O'Sullivan was released on bail of €50,000 on condition that he live at his home address, report weekly to his local garda station and make no contact with potential witnesses. The case was adjourned until June, when the book of evidence is expected to be served.""",
),
dict(
    family_id="P0002", name_origin="Russian", name="variant", second_person=None,
    # Transliteration: Yekaterina -> Ekaterina
    customer=dict(full_name="Yekaterina Sokolova", date_of_birth="1988-01-30", nationality="Russian",
                  city="Novosibirsk", occupation="Chief accountant", employer="Sibirsky Polimer"),
    outlet="Ob River Financial Review", published_date="2026-05-19",
    headline="Accountant accused of laundering funds through fake grain exports",
    dob_phrase=", born on {d}", employer_phrase=" at Sibirsky Polimer",
    alt_city="Tomsk", alt_dob="1988-10-03",
    body="""Ekaterina Sokolova{dob}, a chief accountant{employer} in {city}, has been placed under house arrest on suspicion of laundering about 380 million roubles through a network of shell companies that claimed to export grain to Central Asia.

Investigators say the scheme ran from 2021 until last autumn. Companies registered to nominee directors allegedly signed contracts for wheat and barley shipments that never left the warehouse, then used forged customs declarations to justify large transfers abroad. Prosecutors believe the money originated from tax evasion by several regional construction firms.

According to the investigative committee, Sokolova is suspected of preparing the accounting records that made the fictitious exports look genuine, including shipping invoices, quality certificates and bank payment orders. Officers seized laptops, stamps belonging to eleven companies and handwritten ledgers during a search of her flat in {city} last week.

Her lawyer, Igor Belousov, said his client was "a salaried employee who signed what she was given" and had no knowledge of where the money went. He argued that house arrest was disproportionate because she had attended every interview voluntarily.

The case is part of a wider inquiry into so-called "paper exporters", firms that exist only to move money out of the country under the cover of trade. Officials say similar schemes have been uncovered in several regions this year, and that grain contracts are a favourite because shipments are difficult to verify after the fact.

A court ordered Sokolova to remain at home for two months, barred her from using the internet and prohibited contact with other suspects in the case. If convicted of large-scale money laundering, she faces up to seven years in prison.

Two other suspects, described only as directors of the shell companies, were detained earlier this month. Investigators said they were also examining the role of the bank that processed the transfers, which has not been named.""",
),
dict(
    family_id="P0003", name_origin="Spanish", name="variant", second_person=None,
    # Nickname: Francisco -> Paco
    customer=dict(full_name="Francisco Javier Ruiz Montoya", date_of_birth="1975-11-05", nationality="Mexican",
                  city="Guadalajara", occupation="Customs broker", employer="Agencia Aduanal Cordillera"),
    outlet="El Observador Económico", published_date="2026-06-02",
    headline="Customs broker accused of duty-evasion scheme worth 90 million pesos",
    dob_phrase=" (born {d})", employer_phrase=" at Agencia Aduanal Cordillera",
    alt_city="Monterrey", alt_dob="1976-11-05",
    body="""Federal prosecutors have charged Paco Ruiz Montoya{dob}, a customs broker{employer} based in {city}, with tax fraud and operations with illicit funds, alleging that he helped importers bring in Asian textiles under false descriptions to avoid duties.

According to the indictment, between 2022 and 2025 containers of finished clothing were declared as low-tariff raw materials such as polyester thread and industrial cloth. Importers allegedly paid a fixed fee per container for the paperwork, and the duties avoided are estimated at more than 90 million pesos.

Prosecutors say Ruiz Montoya filed hundreds of declarations using the tax identities of companies that had stopped trading years earlier. Some of those companies were registered to the addresses of elderly people who told investigators they had never heard of them.

The case came to light after customs officers at the port of Manzanillo opened a container declared as "cotton yarn" and found 14,000 pairs of jeans. Tracing the shipment led them to a group of importers in the capital and, eventually, to the brokerage records.

In a written statement, his lawyer, Mariana Esquivel, said her client "acted in good faith on documents supplied by his clients" and that brokers cannot be expected to inspect every container. She said he would prove his innocence in court.

A judge ordered Ruiz Montoya to wear an electronic monitoring device and to appear before the court every fifteen days while the investigation continues. His broker's licence has been suspended pending the outcome of the case.

The tax authority said the case was one of the largest of its kind this year and that it was reviewing more than 600 declarations linked to the same importers. Officials did not rule out charges against other brokers who handled shipments for the group.

If convicted, Ruiz Montoya could face up to nine years in prison.""",
),
dict(
    family_id="P0004", name_origin="Polish", name="exact", second_person="Bartłomiej Wróbel",
    # Second person: co-accused with a similar name and the same occupation
    customer=dict(full_name="Bartosz Wróblewski", date_of_birth="1982-06-17", nationality="Polish",
                  city="Poznań", occupation="Logistics manager", employer="Warta Cargo"),
    outlet="Kurier Gospodarczy", published_date="2026-03-10",
    headline="Logistics manager charged in fuel VAT carousel",
    dob_phrase=" (born {d})", employer_phrase=" at Warta Cargo",
    alt_city="Łódź", alt_dob="1982-07-16",
    body="""Prosecutors have charged Bartosz Wróblewski{dob}, a logistics manager{employer} who lives in {city}, with taking part in a fuel-trading VAT carousel that they say cost the state treasury about 47 million złoty.

According to the indictment filed on Friday, the group bought diesel from suppliers in Lithuania and Slovakia through a chain of short-lived companies, sold it on domestically and disappeared before paying the VAT due. Buyers further down the chain then reclaimed the tax as if it had been paid.

Wróblewski is accused of arranging transport documents that made it appear the fuel had been delivered to customers in Germany, allowing the companies to claim a zero rate on exports. Prosecutors say tanker drivers were told to switch off their GPS units and that the fuel was in fact sold at petrol stations across the country.

A second man, Bartłomiej Wróbel, is charged in the same case. Wróbel, also a logistics manager, worked for one of the fuel traders and is accused of creating the companies at the start of the chain. Investigators say the two men met at an industry conference in 2020 and that their similar names caused confusion even among the other suspects, some of whom referred to them as "the two Bartos".

Both men deny the charges. Wróblewski's lawyer, Joanna Pietrzak, said her client had only followed instructions from customers and had no reason to doubt that the deliveries were genuine. Wróbel's lawyer declined to comment.

The case will be heard by the regional court. Eleven people have been charged in total, including the owners of four fuel companies and two accountants. If convicted, the main defendants face up to 25 years in prison under the law on large-scale VAT fraud.

Prosecutors have seized property worth about 9 million złoty, including two houses, several cars and a yacht moored on the Baltic coast.""",
),
dict(
    family_id="P0005", name_origin="Turkish", name="exact", second_person="Emre Şahinoğlu",
    # Second person: cousin with the same surname and the same occupation, questioned as a witness
    customer=dict(full_name="Elif Şahinoğlu", date_of_birth="1990-04-09", nationality="Turkish",
                  city="Bursa", occupation="Pharmacist", employer="Yeşilada Eczanesi"),
    outlet="Marmara Finans Gazetesi", published_date="2026-07-07",
    headline="Pharmacist detained over fake prescription reimbursement claims",
    dob_phrase=" (born {d})", employer_phrase=" at Yeşilada Eczanesi",
    alt_city="Eskişehir", alt_dob="1990-09-04",
    body="""Elif Şahinoğlu{dob}, a pharmacist{employer} in {city}, has been detained in an investigation into fraudulent claims made to the state social security fund for medicines that were never dispensed.

Prosecutors allege that between 2023 and 2025 the pharmacy submitted reimbursement claims for expensive cancer and rheumatology drugs using the identity numbers of patients who had never visited it. Investigators estimate the losses at about 31 million lira.

According to the indictment, the identity details were obtained from a clinic worker who sold patient lists, and prescriptions were generated through accounts belonging to doctors who were on leave or had retired. Boxes of medicine recorded as dispensed were allegedly sold to wholesalers and exported.

Şahinoğlu's cousin, Emre Şahinoğlu, who is also a pharmacist and runs a pharmacy in İzmir, was questioned as a witness. Prosecutors said they were examining whether drugs from both pharmacies were sold to the same wholesaler, but he has not been accused of any wrongdoing and was released after giving a statement.

Police carried out searches at nine addresses, seizing computers, prescription records and about 2 million lira in cash. Eight people were detained, including the clinic worker, two wholesale traders and a courier.

Şahinoğlu denied the allegations during questioning, according to her lawyer, Burak Demirel. He said the claims had been filed by an automated system and that his client had been "the victim of a data theft she knew nothing about". A court ordered her to remain in custody pending trial.

The social security fund said it had introduced additional checks on high-value prescriptions and was reviewing claims from other pharmacies. Officials said fraud involving cancer drugs was particularly damaging because it drained money intended for seriously ill patients.

The indictment is expected to be completed within three months.""",
),
dict(
    family_id="P0006", name_origin="Yoruba", name="exact", second_person="Folasade Adeyemi",
    # Second person: sister with the same surname and a similar first name; an account was opened in her name
    customer=dict(full_name="Folake Adeyemi", date_of_birth="1984-12-02", nationality="Nigerian",
                  city="Ibadan", occupation="Branch manager", employer="Crestline Microfinance Bank"),
    outlet="The Commerce Herald", published_date="2026-02-24",
    headline="Bank manager arraigned over N1.2bn loan fraud",
    dob_phrase=", born on {d}", employer_phrase=" at Crestline Microfinance Bank",
    alt_city="Abeokuta", alt_dob="1985-01-12",
    body="""The anti-graft agency has arraigned Folake Adeyemi{dob}, a branch manager{employer} in {city}, on a 14-count charge of conspiracy, obtaining by false pretences and money laundering linked to loans worth about N1.2 billion.

The prosecution told the Federal High Court that between 2022 and 2024 the branch approved more than 300 loans to borrowers who did not exist. Applications were allegedly supported by fake employment letters, forged guarantor forms and identity documents belonging to people who had applied for jobs advertised online.

According to the charge, the loan proceeds were transferred within days to accounts controlled by a small group of traders, who converted the money into dollars through bureau de change operators. Investigators say some of the funds were used to buy land and two filling stations.

Adeyemi pleaded not guilty to all counts. Her counsel, Babatunde Okafor, asked the court to grant her bail, arguing that she had honoured every invitation from investigators and was not a flight risk.

The court also heard from an investigator that Adeyemi's younger sister, Folasade Adeyemi, a civil servant, had been questioned after one of the accounts was found to have been opened in her name. The investigator said Folasade Adeyemi told officers she had never operated the account and had reported her identity card stolen in 2021. She has not been charged.

Justice Ngozi Eze granted the defendant bail in the sum of N50 million with two sureties, one of whom must own property within the court's jurisdiction. She also ordered the defendant to deposit her international passport with the court registry.

Regulators said they were reviewing lending controls at small lenders and would publish new guidance on verifying the identity of borrowers and guarantors.

The case was adjourned to April for the start of trial.""",
),
dict(
    family_id="P0007", name_origin="Chinese", name="exact", second_person="Zhou Minghao",
    # Second person: unrelated co-suspect with a near-identical name
    customer=dict(full_name="Zhou Minghui", date_of_birth="1987-03-25", nationality="Chinese",
                  city="Hangzhou", occupation="Sales director", employer="Lanxin Smart Lighting"),
    outlet="Eastern Trade Observer", published_date="2026-08-18",
    headline="Sales director held over export tax rebate fraud",
    dob_phrase=" (born {d})", employer_phrase=" at Lanxin Smart Lighting",
    alt_city="Ningbo", alt_dob="1987-05-23",
    body="""Police have detained Zhou Minghui{dob}, a sales director{employer} in {city}, on suspicion of obtaining export tax rebates worth about 58 million yuan by inflating the value of goods shipped abroad.

Investigators allege that from 2021 to 2025 a group of trading companies declared shipments of LED lamps and fittings at several times their real value. Because exporters can reclaim value-added tax on goods sent overseas, the inflated declarations allegedly allowed the companies to collect rebates far larger than any tax actually paid.

According to the police statement, Zhou is suspected of arranging buyers abroad who agreed to accept the overpriced invoices in return for a commission. The buyers would then send part of the money back through informal channels, so that the payments appeared to match the declared values.

A freight forwarder named Zhou Minghao was also detained. Police said the two are not related despite their similar names, and that he is suspected of preparing the shipping documents. Officers said his company handled more than 900 containers linked to the scheme.

The case was uncovered when tax officials noticed that the rebates claimed by a handful of small trading firms had grown more than tenfold in two years while their staff numbers stayed the same. A joint team of police, tax and customs officers spent eight months reviewing shipping records and bank transfers.

Officers froze bank accounts holding about 12 million yuan and seized three flats. Seven people have been detained in total.

Zhou Minghui's family could not be reached for comment, and it was not clear whether she had appointed a lawyer. Obtaining export tax rebates by fraud can be punished with more than ten years' imprisonment in serious cases.

Tax authorities said they would step up checks on exporters whose declared prices differ sharply from market levels.""",
),
dict(
    family_id="P0008", name_origin="Tamil", name="exact", second_person="Karthik Raman",
    # Second person: same first name and the same profession; raised the alarm, not involved
    customer=dict(full_name="Karthik Subramanian", date_of_birth="1980-09-14", nationality="Indian",
                  city="Chennai", occupation="Chartered accountant", employer="Kaveri Advisory Partners"),
    outlet="Coromandel Finance Review", published_date="2026-09-08",
    headline="Chartered accountant arrested in GST fake-invoice racket",
    dob_phrase=", born on {d}", employer_phrase=" with Kaveri Advisory Partners",
    alt_city="Coimbatore", alt_dob="1980-09-24",
    body="""Officers of the tax intelligence wing have arrested Karthik Subramanian{dob}, a chartered accountant{employer} in {city}, for allegedly running a racket that issued fake goods and services tax invoices worth about ₹420 crore.

Officials said the racket used more than 60 shell firms registered in the names of daily-wage workers, who were paid small sums for their identity documents. The firms issued invoices for steel, copper scrap and electronic goods without supplying anything, allowing buyers to claim input tax credit of about ₹75 crore.

According to the arrest memo, Subramanian is suspected of filing returns for the shell firms and managing their bank accounts, and of charging buyers a commission of between two and four per cent of the invoice value. Officers recovered rubber stamps, SIM cards and login details for dozens of tax accounts during searches.

The investigation began after another chartered accountant, Karthik Raman, flagged unusual credit claims while auditing one of the buying companies last year. Officials said Raman, who shares a first name and profession with the accused but has no connection to him, was not involved in the racket and has assisted the investigation.

Subramanian was produced before a magistrate, who remanded him in judicial custody for fifteen days. His advocate, R. Meenakshi, said the arrest was illegal because her client had not been given an opportunity to explain the transactions, and that he had merely provided accounting services to clients who presented themselves as genuine traders.

Officials said they were tracing the beneficiaries of the input tax credit and expected to issue notices to more than 40 companies. Fake-invoice rackets have become a major focus for tax authorities, who say such schemes cost the exchequer thousands of crores every year.

The professional body for accountants said it would examine the case once the investigation was complete. If convicted, Subramanian could face up to five years in prison and a fine.""",
),
dict(
    family_id="P0009", name_origin="Arabic", name="exact", second_person="Rania Haddad",
    # Second person: sister-in-law with the same surname, registered buyer of some flats, not charged
    customer=dict(full_name="Yasmin Haddad", date_of_birth="1992-07-03", nationality="Jordanian",
                  city="Amman", occupation="Real estate agent", employer="Dar Al Zaytoun Properties"),
    outlet="Levant Business Review", published_date="2026-10-13",
    headline="Estate agent charged with laundering money through property sales",
    dob_phrase=" (born {d})", employer_phrase=" at Dar Al Zaytoun Properties",
    alt_city="Irbid", alt_dob="1991-07-03",
    body="""Prosecutors have charged Yasmin Haddad{dob}, a real estate agent{employer} in {city}, with money laundering, alleging that she helped clients disguise the origin of about 9 million dinars by buying and reselling apartments at inflated prices.

According to the charge sheet, between 2022 and 2025 the same flats were sold several times within months, each time at a higher price, to buyers who were relatives or employees of a small group of investors. Prosecutors say the rising sale prices created a paper trail that made illicit cash appear to be legitimate property profits.

Investigators allege that Haddad found the properties, prepared the sale contracts and arranged valuations from a surveyor who has also been charged. They say she received commissions far above the market rate, paid partly in cash and partly in gold.

The charge sheet names Rania Haddad, the accused's sister-in-law, as the registered buyer of four of the apartments. Prosecutors said Rania Haddad told investigators she had signed documents at the request of family members without understanding them, and she has not been charged. Her lawyer said she was cooperating fully.

The case began with a report from the financial intelligence unit, which flagged a series of large cash deposits made shortly before property transfers. Investigators then traced the deposits to individuals already under investigation for fuel smuggling.

Yasmin Haddad appeared before the court on Sunday and denied the charges. Her lawyer, Khaled Nimri, said his client had simply done her job and that it was not the role of an estate agent to investigate where buyers obtained their money. The court released her on bail and banned her from travelling abroad.

The land department said it would tighten reporting rules for repeated sales of the same property within a short period.

If convicted, Yasmin Haddad faces up to five years in prison and the confiscation of any proceeds of crime.""",
),
dict(
    family_id="P0010", name_origin="Japanese", name="exact", second_person=None,
    customer=dict(full_name="Haruka Morimoto", date_of_birth="1978-10-19", nationality="Japanese",
                  city="Nagoya", occupation="Investment adviser", employer="Kisaragi Securities"),
    outlet="Pacific Markets Journal", published_date="2026-11-03",
    headline="Investment adviser arrested over fake bond scheme",
    dob_phrase=" (born {d})", employer_phrase=" at Kisaragi Securities",
    alt_city="Osaka", alt_dob="1978-12-19",
    body="""Police have arrested Haruka Morimoto{dob}, an investment adviser{employer} in {city}, on suspicion of fraud in connection with the sale of corporate bonds that investigators say did not exist.

Police allege that between 2023 and 2025 more than 200 people, most of them retired, were persuaded to buy bonds supposedly issued by a renewable energy developer and promising annual returns of 8 per cent. The developer was a shell company with no projects, and the money paid for the bonds, about 1.9 billion yen in total, was allegedly used to pay earlier investors and to fund the lifestyles of the organisers.

Investigators suspect Morimoto introduced clients to the scheme and showed them glossy brochures and forged credit ratings. Several victims told police they had trusted her because she had managed their savings for years.

The scheme collapsed last spring when interest payments stopped. Dozens of investors then contacted a consumer affairs centre, which alerted the police. Investigators say they have identified three organisers, two of whom are also in custody.

Police said Morimoto had admitted introducing clients but denied knowing that the bonds were fake. Her lawyer, Takeshi Hamada, said she had been deceived by the organisers along with her clients and had lost her own savings in the scheme.

The financial regulator said it was examining how the bonds came to be sold through registered advisers and was considering administrative action. Industry groups have warned for years that retired investors are especially vulnerable to unregistered bond offerings promising steady returns.

Prosecutors have until later this month to decide whether to indict her. Fraud carries a maximum penalty of ten years in prison.

Victims have formed a group to pursue civil claims and are seeking to recover money held in accounts linked to the organisers.""",
),
]

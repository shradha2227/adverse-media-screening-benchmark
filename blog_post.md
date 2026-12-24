# Can AI do adverse media screening? A small test, and why the easy answer is misleading

Every bank screens its customers against the news. When an article mentions fraud, bribery or money laundering, an
analyst has to answer two questions: is this article about *our* customer, and does it actually accuse them of
anything? Most alerts are false: the name matches but the person doesn't, or the customer is only a victim or witness.
Clearing them is slow, repetitive work, so many teams are asking whether AI models could help.

I built a small, free benchmark to test exactly that step.

## What I built

The benchmark has 150 invented cases. Each pairs a fictional customer profile (name, date of birth, nationality,
city, job and employer) with one short fictional news article. For each case the model must choose one of three
answers: the article is about this customer and accuses them of financial crime; it accuses someone else; or it is
about this customer but is not adverse.

About half the cases are deliberately hard: a nickname or different spelling of the customer's name while every other
detail matches; someone with the same name but a different age, city or employer; or crime vocabulary where the
customer is only the victim, investigator or whistleblower.

I tested three AI models that are free to use, each three times on every case, with the same instructions every time.

## The headline result: the test was too easy

The models were almost perfect. Two of them got every case right in every run. The third scored 99.8%, and its
mistakes came down to a single wrong answer. On the hardest trap, a person with the same name who is provably someone
else, no model ever wrongly flagged the customer.

That mostly tells us about the test, not the models. When everyone scores 100%, a benchmark can't say which model is
better, and even a perfect score on 150 cases is consistent with a true accuracy as low as 97.6%. Real articles are also
messier than mine, which always state a name, age, city and employer in clean English. A real article might give only a
name and a town, quote a translated name, or mention several people at once.

## Humans and models found different things hard

Before running the models, a person checked a sample of cases to make sure the answer key was right. Their only
disagreements were with five cases where the article used a name variant: "Paco" for Francisco, "Sasha" for
Alexandra, a different transliteration of a Russian name. Each time, the person read the variant as a different
individual. The models got all five right, every time, by weighing the matching age, city and employer.

That is not proof that models beat people: the checker was reviewing labels, not screening under real conditions. But
it shows that name variants trip people up, and that the full set of details matters more than the name alone.

## The one mistake

The single wrong answer is the most instructive part. The customer was Siobhán Ní Bhriain, a pharmacy owner in Cork.
The article accused "Siobhan O'Brien", of the same age, owner of the same pharmacy in Cork, of defrauding the health
service. O'Brien is the anglicised form of Ní Bhriain.

The model saw exactly the same case three times. Twice it correctly said this was the customer. Once it decided that
O'Brien and Ní Bhriain were "different surnames" and cleared the alert, despite four other matching details. The
settings were fixed to make answers repeatable, yet the answer changed between runs.

## What it means for screening teams

- **Don't read a perfect score as a guarantee.** Test on your own alerts, with their real mess: missing birth dates,
  several people per article, foreign-language sources.
- **Expect occasional inconsistency.** The same model can answer the same case differently. Keep a person reviewing
  decisions to clear alerts, especially when names differ.
- **Name variants are the hard part for people, too.** Make sure both your analysts and any model are told to weigh
  age, location and employer together, not the name alone.

The next version of this benchmark will add exactly those harder cases. The data, code and every model answer are public.

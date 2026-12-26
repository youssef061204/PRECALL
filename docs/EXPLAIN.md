# PRECALL in plain English

## The problem

Your car starts losing coolant. The dealer says they have never seen it. In fact, 1,768 owners of the same car have told the government the same thing, and the carmaker wrote to its dealers about it. All of that is public, spread over 17 large files that nobody reads.

## What happens when you ask

1. **Your words become numbers.** A small language model turns your sentence into 256 numbers. Sentences about the same fault get similar numbers, even with no words in common. "Smoke and no puddle" lands near "coolant leaking into the cylinder".
2. **They are compared with your car's faults.** Reports about each model were grouped beforehand. The nearest group is your likely fault.
3. **The paperwork is pulled in.** Bulletins and recalls that sit close to that fault are attached. A recall must also concern the same part. That is why a recall for a cracked block heater, which also mentions coolant, is not offered.

All of this runs in your browser.

## The parts worth knowing

**Grouping without looking ahead.** Reports are read in the order they arrived. Each joins the closest existing group or starts a new one. The groups on any past date can be rebuilt exactly, which makes a fair backtest possible.

**Cars that share parts.** No public table says which cars share an engine. But one dealer bulletin often names several cars. Cars that keep appearing together in narrow bulletins probably share hardware. That is how a Lincoln MKC turns up beside a Ford Escape.

**The forecast that failed.** I wanted to predict which faults the government would act on next. The model scored 16.5% on 2013–2022 and a one-line rule scored 17.3%. On years held back for checking, the model did worse. I published the rule and the failure.

**The record.** Each weekly list is hashed, and each log line includes the hash of the line before it. Changing an old forecast breaks the chain, and anyone can check.

## Ten questions an interviewer might ask

**1. Why not call a large language model?** It would cost money for every question, send people's words to a third party, and could invent a recall. Here every line shown is a real record with a number you can look up.

**2. How do you know the search works?** 30 owners' questions, each with 20 reports graded for relevance before any training. Ours scores 87.9, keyword search 77.5, the untrained model 83.7. The gain over the untrained model has a 95% interval of 0.1 to 8.3, so it is real but may be small.

**3. Who labelled the test data?** An AI model, without seeing which system proposed each text. A person has not checked it yet, which is the biggest weakness in the evaluation.

**4. How does a small model beat its teacher?** The gap is 2.0 points with an interval of −0.4 to 4.6, so it may only be a tie. The student saw nothing but car complaints. The teacher is general.

**5. How is leakage avoided in the backtest?** Each forecast sees only records public on that day, with a 14-day delay for complaints. A test deletes everything after 1 January 2014 and checks that the features come out identical to the byte. NHTSA did rewrite some names in 2021, and I cannot undo that.

**6. Why did the model lose?** Few independent events. One investigation can cover twenty cars, so thousands of rows hold only a few hundred real decisions. Those decisions also depend on politics and staffing.

**7. "Growth" beat your rule in 2023–2025. Why not switch?** Because those years were for checking the choice. Switching after seeing the answer would make the check worthless. Both lists are frozen every week, so new data will decide.

**8. What broke along the way?** The usual way of shrinking a model gave different vectors in Python and in the browser, because it also rounds the arithmetic. I kept the weights in 8 bits and did the arithmetic in full precision. Recalls also matched badly until I removed the long list of vehicles at the start, which had used up everything the model reads.

**9. How does it run for free?** Matching happens on the visitor's device, so the host only serves files. A scheduled job adds the new records, regroups and republishes.

**10. What would you do next?** Get people to check the labels, collect "was this your problem?" answers, and add sales figures so faults can be compared per car sold.

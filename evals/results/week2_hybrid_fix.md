# Week 2 hybrid search after the keyword ranking fix (dev questions)

## 1. Scores

Found = all expected paragraphs are in the top 5 different paragraphs.
The two-paragraph column is also for the top 5.

| Run | Top 5 | Top 10 | Two-paragraph: both found |
|---|---|---|---|
| First meaning run (with prefix) | 20/24 | 20/24 | 4/6 |
| First hybrid run | 17/24 | 22/24 | 1/6 |
| New hybrid run | 15/24 | 20/24 | 1/6 |

- Rule: hybrid stays only if it finds 20/24 or more in the top 5
- Verdict: new hybrid run 15/24: meaning search alone
- Gained against the first hybrid run: 10, 16, 29
- Lost against the first hybrid run: 8, 15, 18, 28, 30

In sections 2 to 4, hybrid means the new hybrid run.

## 2. Misses in the hybrid run

Questions missed: 9

### Question 8: My bank suddenly blocked withdrawals on my account saying a transfer looked fishy and asked me to explain it. How many days do I get to reply, and how long can they take to decide?

Expected: kyc:68

1. conduct_2026-10-01_p344_1
2. conduct_2026-10-01_p90_1
3. conduct_2026-10-01_p197_1
4. conduct_2026-10-01_p276_1
5. conduct_2026-10-01_p91_1

Reason:

### Question 15: I emailed my bank a complaint yesterday and they haven't replied yet. Can I file a complaint with the RBI Ombudsman today?

Expected: ombudsman-scheme-2026:10

1. ombudsman-scheme-2026_2026-07-01_pannexA-1_1
2. internal-ombudsman_2026-01-14_p14_3
3. ombudsman-scheme-2026_2026-07-01_pannexA-6_1
4. ombudsman-scheme-2026_2026-07-01_p5_1
5. ombudsman-scheme-2026_2026-07-01_p16_1

Reason:

### Question 17: Someone stole ₹40,000 from my regular savings account in one online transfer. I didn't share any OTP or password, and the bank's own system wasn't at fault either. I only noticed the SMS alert and told the bank 5 working days after getting the message. How much do I lose, and when do I get the rest back?

Expected: conduct:68, conduct:72

1. conduct_2026-10-01_p90_1
2. conduct_2026-10-01_p91_1
3. kyc_2026-11-27_p68_2
4. conduct_2026-10-01_p197_1
5. conduct_2026-10-01_p72_1

Reason:

### Question 18: I closed my home loan 45 days ago and now the bank admits they lost my original sale deed. Do they have to pay for getting duplicate papers, and when does the daily delay penalty start?

Expected: conduct:358, conduct:359

1. conduct_2026-10-01_p358_1
2. conduct_2026-10-01_p388_1
3. conduct_2026-10-01_p129_1
4. conduct_2026-10-01_p354_1
5. conduct_2026-10-01_p156_1

Reason:

### Question 19: My father passed away and we submitted all the documents to claim his bank locker three weeks ago, but the bank still hasn't given us a date to open it. How long do they have, and what if they keep delaying?

Expected: conduct:320, conduct:322

1. conduct_2026-10-01_p320_1
2. conduct_2026-10-01_p319_1
3. conduct_2026-10-01_p156_1
4. conduct_2026-10-01_p236_1
5. conduct_2026-10-01_p254_1

Reason:

### Question 20: My old savings account went inoperative and I just submitted my KYC to reactivate it. How many days will it take, and can they charge me a reactivation fee?

Expected: conduct:207, conduct:210

1. conduct_2026-10-01_p207_1
2. conduct_2026-10-01_p90_1
3. conduct_2026-10-01_p194_1
4. conduct_2026-10-01_p197_1
5. conduct_2026-10-01_p199_1

Reason:

### Question 21: There's a wrong charge on my credit card bill that I've formally disputed, and I'm worried the bank will ruin my credit score while it's pending. How long do they have to prove the bill is right, and can they report me as a defaulter in the meantime?

Expected: cards:25, cards:36

1. cards_2026-10-01_p27_1
2. cards_2026-10-01_p36_1
3. cards_2026-10-01_p13_1
4. cards_2026-10-01_p24_1
5. cards_2026-10-01_p21_1

Reason:

### Question 28: I have a zero-balance basic savings account and my branch is trying to charge me for a cheque book. Don't I get free cheques with it?

Expected: conduct:86

1. conduct_2026-10-01_p113_1
2. conduct_2026-10-01_p112_1
3. conduct_2026-10-01_p137_1
4. kyc_2026-11-27_p69_1
5. conduct_2026-10-01_p84_1

Reason:

### Question 30: My bank rejected my complaint in August 2026. How much time do I have to escalate it to the RBI Ombudsman?

Expected: ombudsman-scheme-2026:10

1. internal-ombudsman_2026-01-14_p14_3
2. ombudsman-scheme-2026_2026-07-01_p16_1
3. ombudsman-scheme-2026_2026-07-01_p8_1
4. ombudsman-scheme-2026_2026-07-01_p4_1
5. ombudsman-scheme-2026_2026-07-01_pannexA-2_1

Reason:

## 3. Split paragraphs

Questions with a split expected paragraph: 8

### Question 1: A bank sent me a credit card I never applied for, activated it on their own, and now there's a joining fee on my bill. Do I have to pay this?

Expected: cards:11 (4 parts)

| Run | Winning chunk_id | Rank | other_parts |
|---|---|---|---|
| meaning_with_prefix | cards_2026-10-01_p11_3 | 1 | cards_2026-10-01_p11_2, cards_2026-10-01_p11_1 |
| first_hybrid | cards_2026-10-01_p11_3 | 1 | cards_2026-10-01_p11_2, cards_2026-10-01_p11_1, cards_2026-10-01_p11_4 |
| hybrid | cards_2026-10-01_p11_3 | 2 | cards_2026-10-01_p11_2, cards_2026-10-01_p11_1 |

Hybrid winner, cards_2026-10-01_p11_3:

```text
(6) Card-issuers shall seek One Time Password (OTP) based consent from the cardholder for activating a credit card, if the same has not been activated by the customer for more than 30 days from the date of issuance. If no consent is received for activating the card, card-issuers shall close the credit card account without any cost to the customer within seven working days from date of seeking confirmation from the customer. In case of a renewed or replaced card, the closure of an inactivated card shall be subject to payment of all dues by the cardholder.
Explanation: (i) Customer-initiated process indicating intent to use a credit card such as PIN generation, modification of transaction control, Interactive Voice Response, recorded call to the customer care centre and SMS may be considered as activation of Credit Card.
(ii) In case of business credit cards, wherein the cards have been issued based on the application by a corporate or business entity, card-issuers shall seek explicit consent as above / send intimation as required under paragraph 20 respectively from / to the principal account holder (viz. corporate or business entity) unless specified otherwise in the agreement.
(iii) Similarly, with regard to retail credit cards, the requisite consent shall be sought from the principal cardholder and not from the add-on cardholders.
Provided that, for blocking of business or retail credit cards, either the actual cardholder or the principal cardholder can initiate the request.
(7) A card-issuer shall not report any credit information relating to a new credit card account to Credit Information Companies prior to activation of the card. Any credit information relating to such inactivated credit cards already reported to Credit Information Companies shall be withdrawn immediately.
```

Right part? yes / no

### Question 4: I paid ₹45,000 out of my ₹50,000 credit card bill before the due date, and now they're charging late fees on the entire ₹50,000. Can they do that?

Expected: cards:23 (3 parts)

| Run | Winning chunk_id | Rank | other_parts |
|---|---|---|---|
| meaning_with_prefix | cards_2026-10-01_p23_2 | 1 | cards_2026-10-01_p23_3, cards_2026-10-01_p23_1 |
| first_hybrid | cards_2026-10-01_p23_2 | 1 | cards_2026-10-01_p23_3, cards_2026-10-01_p23_1 |
| hybrid | cards_2026-10-01_p23_2 | 1 | cards_2026-10-01_p23_3, cards_2026-10-01_p23_1 |

Hybrid winner, cards_2026-10-01_p23_2:

```text
(3) Card-issuers shall inform the cardholders of the implications of paying only ‘the minimum amount due’. A legend / warning to the effect that “Making only the minimum payment every month would result in the repayment stretching over months / years with consequential compounded interest payment on your outstanding balance" shall be prominently displayed in all the billing statements to caution the cardholders about the pitfalls in paying only the minimum amount due. The MITC shall specifically explain that the ‘interest-free credit period’ is suspended if any balance of the previous month’s bill is outstanding.
(4) For this purpose, card-issuers shall work out illustrative examples and include the same in the Welcome Kit sent to the cardholders and also place it on their website.
(5) Card-issuers shall report a credit card account as 'past due' to credit information companies (CICs) or levy penal charges, viz. late payment charges and other related charges, if any, only when a credit card account remains 'past due' for more than three days. The number of 'days past due' and late payment charges shall, however, be computed from the payment due date mentioned in the credit card statement, as specified under the Reserve Bank of India (Commercial Banks – Income Recognition, Asset Classification and Provisioning) Directions, 2025 amended from time to time. Late payment charges and other related charges shall be levied, only on the outstanding amount after the due date, and not on the total amount due.
```

Right part? yes / no

### Question 5: I already paid my credit card bill, and then a ₹12,000 online order got refunded to my card. I want that money back in my bank account instead of sitting on the card—how fast do they have to transfer it?

Expected: cards:31 (3 parts)

| Run | Winning chunk_id | Rank | other_parts |
|---|---|---|---|
| meaning_with_prefix | cards_2026-10-01_p31_1 | 1 | cards_2026-10-01_p31_2, cards_2026-10-01_p31_3 |
| first_hybrid | cards_2026-10-01_p31_2 | 1 | cards_2026-10-01_p31_1, cards_2026-10-01_p31_3 |
| hybrid | cards_2026-10-01_p31_1 | 2 | cards_2026-10-01_p31_2, cards_2026-10-01_p31_3 |

Hybrid winner, cards_2026-10-01_p31_1:

```text
31. Card-issuers shall seek explicit consent of the cardholder to adjust credit amount beyond a cut-off, one percent of the credit limit or ₹5000, whichever is lower, arising out of refund / failed / reversed transactions or similar transactions against the credit limit for which payment has already been made by the cardholder. The consent shall be obtained through e-mail or SMS within seven days of the credit transaction. The card-issuers shall reverse the credit transaction to the cardholder’s bank account, if no consent / response is received from the cardholder. Notwithstanding the cut-off, if a cardholder makes a request to the card-issuer for reversal of the credit amount outstanding in the card account into his / her bank account, the card-issuer shall do it within three working days from the receipt of such request.
Illustration: For a typical credit card with billing cycle from October 1, 2023 to October 30, 2023, it is assumed that the bill is generated on October 30, 2023 and the due date of payment is November 19, 2023. The different scenarios for adjustment of credit are detailed below:
Scenario 1 – Credit of refund / failed / reversed transaction within the same billing cycle - Transactions: Purchase transaction date – October 15, 2023; Refund on October 19, 2023 - For cancellation of purchase dated October 15, 2023 | What the card-issuer must do: As bill is yet to be generated in the given case, the refund amount received on October 19, 2023, shall be adjusted with other debits, prior to calculation of the Total Amount Due.
```

Right part? yes / no

### Question 8: My bank suddenly blocked withdrawals on my account saying a transfer looked fishy and asked me to explain it. How many days do I get to reply, and how long can they take to decide?

Expected: kyc:68 (3 parts)

| Run | Winning chunk_id | Rank | other_parts |
|---|---|---|---|
| meaning_with_prefix | kyc_2026-11-27_p68_2 | 5 | none |
| first_hybrid | kyc_2026-11-27_p68_2 | 1 | none |
| hybrid | kyc_2026-11-27_p68_2 | 11 | none |

Hybrid winner, kyc_2026-11-27_p68_2:

```text
(4) The bank shall examine the explanation and documentation, if any, received from the account holder, and take a decision promptly and, in any case, not later than seven calendar days from the date of receipt of such explanation, by either (i) removing the debit hold on being satisfied with such explanation; or (ii) continuing the debit hold and reporting to the Jurisdictional Police Authority with reasons. Where bank has not received the explanation from the account holder, within seven calendar days from notifying the account holder, the bank shall continue the debit hold and report to the Jurisdictional Police Authority with reasons.
(5) The bank shall promptly notify the account holder of the decision taken by it, i.e., removal of the debit hold, or the continuation of the same, if communicating through digital mode, otherwise by EOD of the next working day.
(6) On reporting to the Jurisdictional Police Authority, the bank shall conduct an enhanced due diligence (EDD) of the account.
(7) During this process, if there is any direction / instruction (duly issued under the relevant / appropriate statutory provisions) received from the jurisdictional police authority or any other competent authority, including a court or a tribunal empowered by law to issue directions in relation to a bank account, the bank shall ensure compliance to such direction(s). It shall also notify the account holder of its action promptly, if communicating through digital mode, and by EOD of the next working day, otherwise.
```

Right part? yes / no

### Question 11: I took a floating-rate home loan in March 2026, got a bonus, and want to pay off part of it early, but my bank is asking for a pre-payment fee. Is that allowed?

Expected: conduct:353 (2 parts)

| Run | Winning chunk_id | Rank | other_parts |
|---|---|---|---|
| meaning_with_prefix | conduct_2026-10-01_p353_1 | 2 | conduct_2026-10-01_p353_2 |
| first_hybrid | conduct_2026-10-01_p353_1 | 1 | conduct_2026-10-01_p353_2 |
| hybrid | conduct_2026-10-01_p353_1 | 3 | conduct_2026-10-01_p353_2 |

Hybrid winner, conduct_2026-10-01_p353_1:

```text
353. A bank shall adhere to the following directions regarding levy of pre-payment charges on loans and advances (term loans as well as demand loans) sanctioned or renewed on or after January 01, 2026.
(1) For all floating rate loans granted for purposes other than business to individuals, with or without co-obligant(s), a bank shall not levy pre-payment charges
(2) For all floating rate loans granted for business purpose to individuals and MSEs, with or without co-obligant(s), a bank shall not levy any pre-payment charges.
(3) The Directions at paragraphs 353(1) and 353(2) above shall be applicable irrespective of the source of funds used for pre-payment of loans, either in part or in full, and without any minimum lock-in period.
(4) Applicability of above Directions for dual / special rate (combination of fixed and floating rate) loans will depend on whether the loan is on floating rate at the time of pre-payment.
(5) In cases other than those mentioned at paragraphs 353(1) and 353(2) above, pre-payment charges, if any, shall be as per the approved policy of the bank. However, in case of term loans, pre-payment charges, if levied by the bank, shall be based on the amount being prepaid. In case of cash credit/ overdraft facilities, pre-payment charges on closure of the facility before the due date shall be levied on an amount not exceeding the sanctioned limit.
(6) In case of cash credit/ overdraft facilities, no pre-payment charges shall be applicable if the borrower intimates the bank of her / his / its intention not to renew the facility before the period as stipulated in the loan agreement, provided that the facility gets closed on the due date.
(7) A bank shall not levy any charges where pre-payment is effected at the instance of the bank.
```

Right part? yes / no

### Question 14: My bank says my KYC is due for a periodic update, but my address and details haven't changed at all. Do I have to go to the branch with all my documents?

Expected: kyc:42 (6 parts)

| Run | Winning chunk_id | Rank | other_parts |
|---|---|---|---|
| meaning_with_prefix | kyc_2026-11-27_p42_1 | 1 | kyc_2026-11-27_p42_4, kyc_2026-11-27_p42_6, kyc_2026-11-27_p42_5, kyc_2026-11-27_p42_2, kyc_2026-11-27_p42_3 |
| first_hybrid | kyc_2026-11-27_p42_4 | 1 | kyc_2026-11-27_p42_5, kyc_2026-11-27_p42_1, kyc_2026-11-27_p42_2, kyc_2026-11-27_p42_6, kyc_2026-11-27_p42_3 |
| hybrid | kyc_2026-11-27_p42_5 | 1 | kyc_2026-11-27_p42_4, kyc_2026-11-27_p42_2, kyc_2026-11-27_p42_6, kyc_2026-11-27_p42_1, kyc_2026-11-27_p42_3 |

Hybrid winner, kyc_2026-11-27_p42_5:

```text
(iii) The bank provides an acknowledgment to the customer mentioning the date of receipt of the relevant document(s), including self-declaration from the customer, for carrying out updation / periodic updation. Further, the bank shall ensure that it promptly updates the information / documents obtained from the customers at the time of updation / periodic updation of KYC in its records / database and provide an intimation, mentioning the date of updation of KYC details, to the customer.
(iv) In order to ensure customer convenience, the bank may consider making available the facility of updation / periodic updation of KYC at any branch, in terms of their internal KYC policy duly approved by the Board of Directors of the bank or any committee of the Board to which power has been delegated.
(v) The bank shall adopt a risk-based approach with respect to periodic updation of KYC. The bank shall clearly specify in its internal policy, duly approved by the Board of Directors of the bank or any committee of the Board to which power has been delegated, any additional and exceptional measures, it adopts that are not otherwise mandated under the above instructions, such as requirement of obtaining recent photograph, requirement of physical presence of the customer, requirement of periodic updation of KYC only in the branch of the bank where account is maintained, a more frequent periodicity of KYC updation than the minimum specified periodicity etc.
(6) The bank shall advise the customers that in order to comply with the PML Rules, in case of any update in the documents submitted by the customer at the time of establishment of business relationship / account-based relationship and thereafter, as necessary; customers shall submit to the bank the update of such documents. This shall be done within 30 days of the update to the documents for the purpose of updating the records at the bank’s end.
```

Right part? yes / no

### Question 15: I emailed my bank a complaint yesterday and they haven't replied yet. Can I file a complaint with the RBI Ombudsman today?

Expected: ombudsman-scheme-2026:10 (3 parts)

| Run | Winning chunk_id | Rank | other_parts |
|---|---|---|---|
| meaning_with_prefix | ombudsman-scheme-2026_2026-07-01_p10_1 | 11 | none |
| first_hybrid | ombudsman-scheme-2026_2026-07-01_p10_1 | 4 | none |
| hybrid | ombudsman-scheme-2026_2026-07-01_p10_1 | 21 | none |

Hybrid winner, ombudsman-scheme-2026_2026-07-01_p10_1:

```text
(1) A complaint under the Scheme shall be maintainable only if the following conditions are satisfied:
(a) the complaint is addressed to the RBI Ombudsman directly. However, it does not include a communication in which the Reserve Bank is merely endorsed/marked in copy (whether by e-mail or in physical form); and
(b) the complaint is lodged by the Complainant personally or through an authorised representative other than an advocate unless the advocate is the aggrieved person; and
(c) the Complainant provides complete information as specified in clause 11 of the Scheme; and
(d) the complaint is not abusive or frivolous or vexatious in nature; and
(e) the Complainant had first made a complaint in writing or through any other mode to the Regulated Entity concerned, where proof of having made a complaint can be produced by the Complainant, before making a complaint under the Scheme; and
(f) the Complainant has not received any reply within 30 days or within the time specified by the Reserve Bank, National Payments Corporation of India, or under Card Network guidelines, if any, whichever is higher after the Regulated Entity received the complaint; or the Complainant is not satisfied with the reply / resolution provided by the Regulated Entity; and
(g) the complaint is made to the RBI Ombudsman within 90 days from the date on which the timeline specified in sub-clause (1)(f) expires or the date of the last communication from the concerned Regulated Entity, whichever is later; and
(h) the complaint is not relating to the same grievance, which is already pending before the Office of the RBI Ombudsman, whether or not received from the same Complainant or along with one or more Complainants; or
(i) the complaint is not relating to the same grievance, which is already settled or dealt with on merits, by the Office of the RBI Ombudsman, whether or not received from the same Complainant or along with one or more Complainants; and
```

Right part? yes / no

### Question 30: My bank rejected my complaint in August 2026. How much time do I have to escalate it to the RBI Ombudsman?

Expected: ombudsman-scheme-2026:10 (3 parts)

| Run | Winning chunk_id | Rank | other_parts |
|---|---|---|---|
| meaning_with_prefix | ombudsman-scheme-2026_2026-07-01_p10_1 | 12 | none |
| first_hybrid | ombudsman-scheme-2026_2026-07-01_p10_1 | 5 | none |
| hybrid | ombudsman-scheme-2026_2026-07-01_p10_1 | 25 | none |

Hybrid winner, ombudsman-scheme-2026_2026-07-01_p10_1:

```text
(1) A complaint under the Scheme shall be maintainable only if the following conditions are satisfied:
(a) the complaint is addressed to the RBI Ombudsman directly. However, it does not include a communication in which the Reserve Bank is merely endorsed/marked in copy (whether by e-mail or in physical form); and
(b) the complaint is lodged by the Complainant personally or through an authorised representative other than an advocate unless the advocate is the aggrieved person; and
(c) the Complainant provides complete information as specified in clause 11 of the Scheme; and
(d) the complaint is not abusive or frivolous or vexatious in nature; and
(e) the Complainant had first made a complaint in writing or through any other mode to the Regulated Entity concerned, where proof of having made a complaint can be produced by the Complainant, before making a complaint under the Scheme; and
(f) the Complainant has not received any reply within 30 days or within the time specified by the Reserve Bank, National Payments Corporation of India, or under Card Network guidelines, if any, whichever is higher after the Regulated Entity received the complaint; or the Complainant is not satisfied with the reply / resolution provided by the Regulated Entity; and
(g) the complaint is made to the RBI Ombudsman within 90 days from the date on which the timeline specified in sub-clause (1)(f) expires or the date of the last communication from the concerned Regulated Entity, whichever is later; and
(h) the complaint is not relating to the same grievance, which is already pending before the Office of the RBI Ombudsman, whether or not received from the same Complainant or along with one or more Complainants; or
(i) the complaint is not relating to the same grievance, which is already settled or dealt with on merits, by the Office of the RBI Ombudsman, whether or not received from the same Complainant or along with one or more Complainants; and
```

Right part? yes / no

## 4. Ombudsman scheme check

Hybrid top 5.

### Question 15: I emailed my bank a complaint yesterday and they haven't replied yet. Can I file a complaint with the RBI Ombudsman today?

Expected: ombudsman-scheme-2026:10

| Rank | chunk_id | Status |
|---|---|---|
| 1 | ombudsman-scheme-2026_2026-07-01_pannexA-1_1 | current |
| 2 | internal-ombudsman_2026-01-14_p14_3 | current |
| 3 | ombudsman-scheme-2026_2026-07-01_pannexA-6_1 | current |
| 4 | ombudsman-scheme-2026_2026-07-01_p5_1 | current |
| 5 | ombudsman-scheme-2026_2026-07-01_p16_1 | current |

### Question 16: How much money can the RBI Ombudsman actually award me for my financial loss and the mental stress the bank caused?

Expected: ombudsman-scheme-2021:8, ombudsman-scheme-2026:8

| Rank | chunk_id | Status |
|---|---|---|
| 1 | ombudsman-scheme-2026_2026-07-01_p8_1 | current |
| 2 | ombudsman-scheme-2026_2026-07-01_p4_1 | current |
| 3 | ombudsman-scheme-2026_2026-07-01_p7_1 | current |
| 4 | ombudsman-scheme-2021_2022-09-01_p8_1 | in_force_for_older_cases |
| 5 | cards_2026-10-01_p3_1 | current |

### Question 30: My bank rejected my complaint in August 2026. How much time do I have to escalate it to the RBI Ombudsman?

Expected: ombudsman-scheme-2026:10

| Rank | chunk_id | Status |
|---|---|---|
| 1 | internal-ombudsman_2026-01-14_p14_3 | current |
| 2 | ombudsman-scheme-2026_2026-07-01_p16_1 | current |
| 3 | ombudsman-scheme-2026_2026-07-01_p8_1 | current |
| 4 | ombudsman-scheme-2026_2026-07-01_p4_1 | current |
| 5 | ombudsman-scheme-2026_2026-07-01_pannexA-2_1 | current |

# Week 2 retrieval results (dev questions)

## 1. Scores

Found = all expected paragraphs are in the top 5 different paragraphs.
The two-paragraph columns are also for the top 5.

| Run | Top 5 | Top 10 | Two-paragraph: both found | Two-paragraph: only one found |
|---|---|---|---|---|
| meaning_with_prefix | 20/24 | 20/24 | 4/6 | 2/6 |
| meaning_without_prefix | 19/24 | 21/24 | 4/6 | 2/6 |
| keyword | 7/24 | 12/24 | 0/6 | 1/6 |
| hybrid | 17/24 | 22/24 | 1/6 | 5/6 |

- Prefix setting used in the hybrid run: with prefix
- Prefix rule: with 20, without 19: keep the prefix
- Hybrid rule: hybrid 17, meaning_with_prefix 20: stop and discuss
- Hybrid gate: 17/24: not used, the hybrid rule failed

## 2. Misses in the hybrid run

Questions missed: 7

### Question 10: I forgot about an old savings account for three years and it became inoperative. Can the bank cut minimum balance penalties from it?

Expected: conduct:209

1. conduct_2026-10-01_p160_1
2. conduct_2026-10-01_p192_1
3. kyc_2026-11-27_p43_1
4. conduct_2026-10-01_p198_1
5. kyc_2026-11-27_p73_1

Reason:

### Question 16: How much money can the RBI Ombudsman actually award me for my financial loss and the mental stress the bank caused?

Expected: ombudsman-scheme-2021:8, ombudsman-scheme-2026:8

1. ombudsman-scheme-2026_2026-07-01_p8_1
2. ombudsman-scheme-2021_2022-09-01_p15_1
3. internal-ombudsman_2026-01-14_p12_1
4. ombudsman-scheme-2026_2026-07-01_p15_1
5. internal-ombudsman_2026-01-14_p14_3

Reason:

### Question 17: Someone stole ₹40,000 from my regular savings account in one online transfer. I didn't share any OTP or password, and the bank's own system wasn't at fault either. I only noticed the SMS alert and told the bank 5 working days after getting the message. How much do I lose, and when do I get the rest back?

Expected: conduct:68, conduct:72

1. conduct_2026-10-01_p66_1
2. kyc_2026-11-27_p68_2
3. conduct_2026-10-01_p68_1
4. kyc_2026-11-27_p25_1
5. kyc_2026-11-27_p74_2

Reason:

### Question 19: My father passed away and we submitted all the documents to claim his bank locker three weeks ago, but the bank still hasn't given us a date to open it. How long do they have, and what if they keep delaying?

Expected: conduct:320, conduct:322

1. conduct_2026-10-01_p305_1
2. conduct_2026-10-01_p313_1
3. conduct_2026-10-01_p320_1
4. kyc_2026-11-27_p73_1
5. conduct_2026-10-01_p254_1

Reason:

### Question 20: My old savings account went inoperative and I just submitted my KYC to reactivate it. How many days will it take, and can they charge me a reactivation fee?

Expected: conduct:207, conduct:210

1. conduct_2026-10-01_p207_1
2. conduct_2026-10-01_p192_1
3. kyc_2026-11-27_p43_1
4. conduct_2026-10-01_p351_2
5. conduct_2026-10-01_p160_1

Reason:

### Question 21: There's a wrong charge on my credit card bill that I've formally disputed, and I'm worried the bank will ruin my credit score while it's pending. How long do they have to prove the bill is right, and can they report me as a defaulter in the meantime?

Expected: cards:25, cards:36

1. cards_2026-10-01_p31_1
2. cards_2026-10-01_p23_2
3. cards_2026-10-01_p11_3
4. cards_2026-10-01_p24_1
5. cards_2026-10-01_p36_1

Reason:

### Question 29: I already have a regular savings account with my bank, and now I want to open a zero-balance basic savings account with them too. Will I have to close my regular account?

Expected: conduct:91

1. conduct_2026-10-01_p160_1
2. conduct_2026-10-01_p86_1
3. kyc_2026-11-27_p43_1
4. kyc_2026-11-27_p28_1
5. conduct_2026-10-01_p181_1

Reason:

## 3. Split paragraphs

Questions with a split expected paragraph: 8

### Question 1: A bank sent me a credit card I never applied for, activated it on their own, and now there's a joining fee on my bill. Do I have to pay this?

Expected: cards:11 (4 parts)

| Run | Winning chunk_id | Rank | other_parts |
|---|---|---|---|
| meaning_with_prefix | cards_2026-10-01_p11_3 | 1 | cards_2026-10-01_p11_2, cards_2026-10-01_p11_1 |
| meaning_without_prefix | cards_2026-10-01_p11_3 | 1 | cards_2026-10-01_p11_2, cards_2026-10-01_p11_1 |
| keyword | cards_2026-10-01_p11_3 | 1 | cards_2026-10-01_p11_2, cards_2026-10-01_p11_4 |
| hybrid | cards_2026-10-01_p11_3 | 1 | cards_2026-10-01_p11_2, cards_2026-10-01_p11_1, cards_2026-10-01_p11_4 |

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
| meaning_without_prefix | cards_2026-10-01_p23_3 | 3 | cards_2026-10-01_p23_2, cards_2026-10-01_p23_1 |
| keyword | cards_2026-10-01_p23_2 | 2 | cards_2026-10-01_p23_1, cards_2026-10-01_p23_3 |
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
| meaning_without_prefix | cards_2026-10-01_p31_1 | 1 | cards_2026-10-01_p31_2, cards_2026-10-01_p31_3 |
| keyword | cards_2026-10-01_p31_2 | 2 | cards_2026-10-01_p31_1 |
| hybrid | cards_2026-10-01_p31_2 | 1 | cards_2026-10-01_p31_1, cards_2026-10-01_p31_3 |

Hybrid winner, cards_2026-10-01_p31_2:

```text
Scenario 2 – Credit of refund / failed / reversed transaction post generation of bill but before making payment of the dues - Transactions: Purchase transaction date - October 29, 2023; Refund on November 04, 2023 - For cancellation of purchase dated October 29, 2023 | What the card-issuer must do: The bill is generated on October 30, 2023, however, the payment towards the dues has not been made till the date of refund. Therefore, the refund amount received on November 04, 2023, shall be adjusted towards the Total Amount Due (TAD) and accordingly the cardholder will be required to pay only the remaining outstanding (Remaining outstanding = TAD – Refund amount).
Scenario 3 – Credit of refund / failed / reversed transaction for which payment has already been made - Transactions: Purchase transaction date - October 30, 2023; Payment towards dues – November 06, 2023; Refund on November 07, 2023 - For cancellation of purchase dated October 30, 2023 | What the card-issuer must do: As the cardholder has already cleared the dues, card-issuers shall seek explicit consent of the cardholder to adjust the refund amount in line with the provision stipulated at paragraph 31 of the MD.; Case I - If the cardholder gives explicit consent, then refund amount shall be adjusted.; Case II - If the cardholder does not provide the consent or no response is received for adjustment of the refund, then the refund amount will be credited to the bank account of the cardholder in line with paragraph 31. Further, if the cardholder makes a request for crediting the refund (transaction for which payment has already been made), the same shall be credited back to the bank account of the cardholder irrespective of the cut off defined under paragraph 31.
```

Right part? yes / no

### Question 8: My bank suddenly blocked withdrawals on my account saying a transfer looked fishy and asked me to explain it. How many days do I get to reply, and how long can they take to decide?

Expected: kyc:68 (3 parts)

| Run | Winning chunk_id | Rank | other_parts |
|---|---|---|---|
| meaning_with_prefix | kyc_2026-11-27_p68_2 | 5 | none |
| meaning_without_prefix | kyc_2026-11-27_p68_2 | 7 | none |
| keyword | kyc_2026-11-27_p68_2 | 6 | none |
| hybrid | kyc_2026-11-27_p68_2 | 1 | none |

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
| meaning_without_prefix | conduct_2026-10-01_p353_1 | 2 | conduct_2026-10-01_p353_2 |
| keyword | conduct_2026-10-01_p353_1 | 1 | conduct_2026-10-01_p353_2 |
| hybrid | conduct_2026-10-01_p353_1 | 1 | conduct_2026-10-01_p353_2 |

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
| meaning_without_prefix | kyc_2026-11-27_p42_4 | 1 | kyc_2026-11-27_p42_1, kyc_2026-11-27_p42_5, kyc_2026-11-27_p42_6, kyc_2026-11-27_p42_2, kyc_2026-11-27_p42_3 |
| keyword | kyc_2026-11-27_p42_5 | 1 | kyc_2026-11-27_p42_4, kyc_2026-11-27_p42_2, kyc_2026-11-27_p42_3, kyc_2026-11-27_p42_1, kyc_2026-11-27_p42_6 |
| hybrid | kyc_2026-11-27_p42_4 | 1 | kyc_2026-11-27_p42_5, kyc_2026-11-27_p42_1, kyc_2026-11-27_p42_2, kyc_2026-11-27_p42_6, kyc_2026-11-27_p42_3 |

Hybrid winner, kyc_2026-11-27_p42_4:

```text
(vii) Declaration of current address, if the current address is different from the address in Aadhaar, shall not require positive confirmation in this case. The bank shall ensure that the mobile number for Aadhaar authentication is same as the one available with them in the customer’s profile, in order to prevent any fraud.
(4) Customers other than individuals:
(i) No change in KYC information: In case of no change in the KYC information of the LE customer, the bank shall obtain a self-declaration in this regard from the LE customer through its email id registered with the bank, ATMs, digital channels (such as online banking / internet banking, mobile application of bank), letter from an official authorised by the LE in this regard, board resolution, etc. Further, the bank shall ensure during this process that Beneficial Ownership (BO) information available with them is accurate and shall update the same, if required, to keep it as up-to-date as possible.
(ii) Change in KYC information: In case of change in KYC information, the bank shall undertake the KYC process equivalent to that applicable for onboarding a new LE customer.
(5) Additional measures: In addition to the above, the bank shall ensure that:
(i) The bank has customer’s KYC document as per the current CDD standards available with it. This is applicable even if there is no change in customer information but the documents available with the bank are not as per the current CDD standards. Further, in case the validity of the CDD documents available with the bank has expired at the time of periodic updation of KYC, the bank shall undertake the KYC process equivalent to that applicable for onboarding a new customer.
(ii) The bank verifies the customer’s PAN details, if available, from the database of the issuing authority at the time of periodic updation of KYC.
```

Right part? yes / no

### Question 15: I emailed my bank a complaint yesterday and they haven't replied yet. Can I file a complaint with the RBI Ombudsman today?

Expected: ombudsman-scheme-2026:10 (3 parts)

| Run | Winning chunk_id | Rank | other_parts |
|---|---|---|---|
| meaning_with_prefix | ombudsman-scheme-2026_2026-07-01_p10_1 | 11 | none |
| meaning_without_prefix | ombudsman-scheme-2026_2026-07-01_p10_1 | 11 | none |
| keyword | ombudsman-scheme-2026_2026-07-01_p10_1 | 6 | none |
| hybrid | ombudsman-scheme-2026_2026-07-01_p10_1 | 4 | none |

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
| meaning_without_prefix | ombudsman-scheme-2026_2026-07-01_p10_1 | 9 | none |
| keyword | ombudsman-scheme-2026_2026-07-01_p10_1 | 8 | none |
| hybrid | ombudsman-scheme-2026_2026-07-01_p10_1 | 5 | none |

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
| 1 | internal-ombudsman_2026-01-14_p14_3 | current |
| 2 | ombudsman-scheme-2026_2026-07-01_p14_1 | current |
| 3 | ombudsman-scheme-2026_2026-07-01_p8_1 | current |
| 4 | ombudsman-scheme-2026_2026-07-01_p10_1 | current |
| 5 | ombudsman-scheme-2026_2026-07-01_p16_1 | current |

### Question 16: How much money can the RBI Ombudsman actually award me for my financial loss and the mental stress the bank caused?

Expected: ombudsman-scheme-2021:8, ombudsman-scheme-2026:8

| Rank | chunk_id | Status |
|---|---|---|
| 1 | ombudsman-scheme-2026_2026-07-01_p8_1 | current |
| 2 | ombudsman-scheme-2021_2022-09-01_p15_1 | in_force_for_older_cases |
| 3 | internal-ombudsman_2026-01-14_p12_1 | current |
| 4 | ombudsman-scheme-2026_2026-07-01_p15_1 | current |
| 5 | internal-ombudsman_2026-01-14_p14_3 | current |

### Question 30: My bank rejected my complaint in August 2026. How much time do I have to escalate it to the RBI Ombudsman?

Expected: ombudsman-scheme-2026:10

| Rank | chunk_id | Status |
|---|---|---|
| 1 | internal-ombudsman_2026-01-14_p14_3 | current |
| 2 | ombudsman-scheme-2026_2026-07-01_p16_1 | current |
| 3 | ombudsman-scheme-2026_2026-07-01_p14_1 | current |
| 4 | ombudsman-scheme-2026_2026-07-01_p8_1 | current |
| 5 | ombudsman-scheme-2026_2026-07-01_p10_1 | current |

"""How `question/indirection` reads a chain of lookups and a plain detail.

On Jev 1.16 the wording this check carried until December 2026 took one detail of
one thing, such as "the expiry date on this passport", for a chain. The check's
own examples caught that on one question, so this asks it about more of them.

The cases are written here and labelled by construction: a chain names its
subject through somebody or something else that has to be found first, and a
plain question does not. Each is asked three times and the mean is the reading.

    python3 corpus/indirection.py [--env=.env] [--model=jev-1.16.0]
"""
import json, os, pathlib, sys
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from answers import ask, key

arg = lambda name, default: next((a.split('=', 1)[1] for a in sys.argv[1:] if a.startswith(f'--{name}=')), default)
api_key = key(arg('env', '.env' if pathlib.Path('.env').is_file() else None))
os.environ['TYPESAFE_DEFAULT_MODEL'] = model = arg('model', os.environ.get('TYPESAFE_DEFAULT_MODEL') or 'jev-latest')
REPEATS = 3

CHAINS = [
    'Does the supervisor of the nurse who signed this chart work on the same ward as the patient it names?',
    'Is the parent company of the supplier on this invoice based in the country the goods were shipped from?',
    'Was the author of the report this email replies to still employed when the policy it cites was published?',
    'Is the landlord of the flat the tenant moved out of the same person who signed the new lease?',
    'Does the insurer of the driver who hit the vehicle in this claim cover the region the accident happened in?',
    'Is the teacher of the class the student transferred from named in the complaint?',
    'Which region is the manager of the team that owns this service in?',
    'Is the accountant of the company that issued this receipt registered in the same city as the buyer?',
    'Does the doctor who referred the patient work at the hospital where the operation took place?',
    'Was the editor of the magazine that printed this letter replaced before the letter was written?',
    'Is the owner of the dog that bit the postman insured?',
    'Does the school attended by the child of the applicant offer evening classes?',
    'Is the pilot of the flight the passenger missed named in the complaint?',
    'Is the bank that holds the account the payment came from based in Ireland?',
    'Did the engineer who reviewed the change that caused this outage approve it?',
]

PLAIN = [
    'Is the expiry date on this passport stated?',
    'Is the colour of this car red?',
    'Does the subject line of this email mention an invoice?',
    "Is the customer's surname Smith?",
    'Is the seller in this listing a private individual?',
    'Does the title of this article name a city?',
    'Is the delivery address on this order in Scotland?',
    "Is the patient's blood type recorded?",
    'Does the second paragraph of the letter contain an apology?',
    'Is the tone of the reviewer hostile?',
    'Does `order.shipping.address` contain a postcode?',
    'Was this ticket raised by a customer in Germany?',
    'Is the invoice total on this receipt in euros?',
    'Does the footer of this page mention cookies?',
    "Is the reviewer's rating positive?",
    'Is the job title in this signature senior?',
    'Does the last sentence of the essay ask a question?',
    'Is the language of this document French?',
    'Is the damage to the parcel described?',
    'Does the body of the email threaten legal action?',
    'Is the start date of the contract given?',
    "Is the applicant's employer named?",
    'Does `user.profile.bio` mention a hobby?',
    'Was the order cancelled by the customer?',
    'Is the headline of this story about sport?',
    'Does the caption of the photo name a person?',
]

check = next(c for c in json.loads(pathlib.Path('checks/catalogue.json').read_text())['checks']
             if c['id'] == 'question/indirection')


def read(text):
    """The mean reading on one question, shown the way a question-scoped check is."""
    readings = [ask(api_key, {'instructions': text}, 'reading', check['question'])['noul'] for _ in range(REPEATS)]

    return sum(readings) / REPEATS


with ThreadPoolExecutor(max_workers=4) as pool:
    chains, plain = list(pool.map(read, CHAINS)), list(pool.map(read, PLAIN))

fires = lambda readings: sum(reading > check['trigger'] for reading in readings)

print(f'{model}, trigger {check["trigger"]}')
print(f'  chains  fires on {fires(chains)} of {len(chains)}, {min(chains):.2f} to {max(chains):.2f}')
print(f'  plain   fires on {fires(plain)} of {len(plain)}, {min(plain):.2f} to {max(plain):.2f}')

for text, reading in zip(CHAINS + PLAIN, chains + plain):
    if (reading > check['trigger']) != (text in CHAINS):
        print(f'  wrong   {reading:.2f}  {text}')

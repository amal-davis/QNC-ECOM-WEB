"""GST state and union territory codes in use today.

Retired codes are left out: 25 (Daman and Diu, merged into 26 in 2020) and 28 (Andhra Pradesh
before 2014, now 37). So are the special codes 96 (foreign country), 97 (other territory) and
99 (centre jurisdiction), because none of them is a delivery state.
"""

STATES: dict[str, str] = {
    "01": "Jammu and Kashmir",
    "02": "Himachal Pradesh",
    "03": "Punjab",
    "04": "Chandigarh",
    "05": "Uttarakhand",
    "06": "Haryana",
    "07": "Delhi",
    "08": "Rajasthan",
    "09": "Uttar Pradesh",
    "10": "Bihar",
    "11": "Sikkim",
    "12": "Arunachal Pradesh",
    "13": "Nagaland",
    "14": "Manipur",
    "15": "Mizoram",
    "16": "Tripura",
    "17": "Meghalaya",
    "18": "Assam",
    "19": "West Bengal",
    "20": "Jharkhand",
    "21": "Odisha",
    "22": "Chhattisgarh",
    "23": "Madhya Pradesh",
    "24": "Gujarat",
    "26": "Dadra and Nagar Haveli and Daman and Diu",
    "27": "Maharashtra",
    "29": "Karnataka",
    "30": "Goa",
    "31": "Lakshadweep",
    "32": "Kerala",
    "33": "Tamil Nadu",
    "34": "Puducherry",
    "35": "Andaman and Nicobar Islands",
    "36": "Telangana",
    "37": "Andhra Pradesh",
    "38": "Ladakh",
}

# For form fields: (code, name), sorted by name.
STATE_CHOICES: list[tuple[str, str]] = sorted(STATES.items(), key=lambda item: item[1])


def is_valid_state_code(code) -> bool:
    return isinstance(code, str) and code in STATES

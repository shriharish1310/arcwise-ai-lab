from __future__ import annotations


KNOWLEDGE_BASE: dict[str, dict[str, str]] = {
    "TCP/IP": {
        "ip address": "An IP address is a logical network address used to route packets between networks. It can change when a device moves to a different network.",
        "mac address": "A MAC address identifies a network interface on the local link. Ethernet frames use MAC addresses for delivery inside the same local network.",
        "arp": "ARP maps an IPv4 address to a MAC address on the local network. A host broadcasts an ARP request and the device that owns the IP replies with its MAC address.",
        "default gateway": "The default gateway is the router a host sends traffic to when the destination is outside the local subnet. The host first uses ARP to learn the gateway interface's MAC address.",
        "tcp": "TCP is a connection-oriented transport protocol. It uses sequence numbers, acknowledgements, retransmission, and flow control to provide ordered, reliable byte delivery.",
        "dns": "DNS translates human-friendly domain names into IP addresses. That lookup happens before the client can address packets to the destination.",
    },
    "SQL": {
        "primary key": "A primary key uniquely identifies each row in a table and cannot contain NULL values.",
        "inner join": "An INNER JOIN returns only rows with matching join keys on both sides.",
        "left join": "A LEFT JOIN keeps every row from the left table and fills right-side columns with NULL when no match exists.",
        "index": "A database index is an auxiliary data structure that speeds reads for selected columns, while adding storage and write overhead.",
        "transaction": "A transaction groups operations into one unit governed by atomicity, consistency, isolation, and durability.",
    },
    "Machine Learning": {
        "supervised learning": "Supervised learning estimates a mapping from labeled examples, where each training input is paired with a target output.",
        "overfitting": "Overfitting happens when a model learns training-specific noise and performs worse on unseen data.",
        "train test split": "A train/test split reserves unseen examples for estimating how well a model generalizes beyond its training data.",
        "precision": "Precision is the fraction of predicted positive cases that are actually positive.",
        "recall": "Recall is the fraction of actual positive cases that the model successfully identifies.",
    },
}


TOPIC_ALIASES = {
    "TCP/IP": ["tcp", "ip address", "mac", "arp", "gateway", "dns", "network", "packet"],
    "SQL": ["sql", "database", "join", "primary key", "index", "transaction", "table"],
    "Machine Learning": ["machine learning", "model", "overfitting", "training", "precision", "recall", "supervised"],
}


QUIZZES = {
    "arp": {
        "question": "A laptop needs to send a frame to its default gateway. What does ARP help it discover?",
        "options": ["The gateway's MAC address", "The website's domain name", "The TCP port number", "The Wi-Fi password"],
        "correct_index": 0,
        "explanation": "The gateway IP is already configured. ARP resolves that local IP address to the gateway interface's MAC address.",
    },
    "default gateway": {
        "question": "When does a host send a packet to its default gateway?",
        "options": ["When the destination is outside its local subnet", "For every local frame", "Only during DNS", "When ARP is disabled"],
        "correct_index": 0,
        "explanation": "The subnet mask tells the host whether a destination is local. Non-local traffic is sent toward the configured gateway.",
    },
    "left join": {
        "question": "Which JOIN keeps unmatched rows from the first table?",
        "options": ["LEFT JOIN", "INNER JOIN", "CROSS JOIN", "SELF JOIN"],
        "correct_index": 0,
        "explanation": "A LEFT JOIN retains every row from the left input and uses NULLs when the right side has no match.",
    },
    "overfitting": {
        "question": "Which result most strongly suggests overfitting?",
        "options": ["High training score and low test score", "Low training and test scores", "Equal train and test scores", "Faster inference"],
        "correct_index": 0,
        "explanation": "A large generalization gap means the model fits training examples but does not transfer well to unseen examples.",
    },
}


def infer_topic(message: str, current_topic: str = "TCP/IP") -> str:
    lowered = message.lower()
    scores = {topic: sum(alias in lowered for alias in aliases) for topic, aliases in TOPIC_ALIASES.items()}
    best = max(scores, key=scores.get)
    return best if scores[best] else current_topic


def mentioned_concepts(message: str, topic: str) -> list[str]:
    lowered = message.lower()
    return [concept for concept in KNOWLEDGE_BASE.get(topic, {}) if concept in lowered]


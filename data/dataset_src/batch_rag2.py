# Extra RAG examples in the EXACT formats backend/main.py now sends:
#  - outline: "Notes:" with the opening words of a file's slides in order (user asks what is in a file)
#  - focused follow-ups: short deictic questions ("explain this slide") with notes from the file in focus
# Each item = (user, assistant)
from batch_rag import Q

JD = "16. Joint Distributions.pptx"
JD_OUTLINE = [
    (f"{JD}, slide 1", "Joint Distributions Probability and Statistics, Dr Hina Dutt, SEECS NUST"),
    (f"{JD}, slide 2", "Joint pmf For discrete X and Y the joint pmf p(x,y) = P(X=x, Y=y) and all entries sum to 1."),
    (f"{JD}, slide 4", "Marginal distributions The marginal pmf of X is found by summing the joint pmf over all values of y."),
    (f"{JD}, slide 5", "Conditional distributions The conditional pmf of X given Y=y is p(x,y) divided by the marginal p_Y(y)."),
    (f"{JD}, slide 6", "Independence X and Y are independent if p(x,y) = p_X(x) p_Y(y) for every pair x, y."),
    (f"{JD}, slide 8", "Covariance Cov(X,Y) = E[XY] - E[X]E[Y] measures how two variables move together."),
]

SCH = "05 Process Scheduling.pptx"
SCH_OUTLINE = [
    (f"{SCH}, slide 1", "Process Scheduling CS-330 Operating Systems"),
    (f"{SCH}, slide 3", "FCFS First Come First Served runs processes in arrival order and can cause the convoy effect."),
    (f"{SCH}, slide 5", "SJF Shortest Job First minimizes average waiting time but needs to know burst times."),
    (f"{SCH}, slide 7", "Round Robin Each process gets a fixed time quantum and then goes to the back of the queue."),
    (f"{SCH}, slide 9", "Priority scheduling runs the highest priority process first and can starve low priority processes."),
]

BT = "Lecture 7 Binary Trees.pptx"
BT_OUTLINE = [
    (f"{BT}, slide 1", "Binary Trees CS-250 Data Structures and Algorithms"),
    (f"{BT}, slide 2", "Tree terminology root, parent, child, leaf, height and depth of a node."),
    (f"{BT}, slide 4", "Tree traversals inorder, preorder and postorder visit nodes in different orders using recursion."),
    (f"{BT}, slide 6", "Binary search tree The left subtree holds smaller keys and the right subtree holds larger keys."),
    (f"{BT}, slide 8", "BST operations Search, insert and delete take O(h) time where h is the height of the tree."),
]

RT = "Networks_Ch4_Routing.pdf"
RT_OUTLINE = [
    (f"{RT}, page 1", "Routing Chapter 4 Computer Networks"),
    (f"{RT}, page 3", "Distance vector routing Each router shares its distance table with its neighbours and updates using Bellman-Ford."),
    (f"{RT}, page 5", "Link state routing Each router floods link information and runs Dijkstra to compute shortest paths."),
    (f"{RT}, page 8", "RIP and OSPF RIP is a distance vector protocol with a hop limit of 15 while OSPF is link state."),
]

NF = "DB Normalization.pptx"
NF_OUTLINE = [
    (f"{NF}, slide 1", "Normalization CS-340 Database Systems"),
    (f"{NF}, slide 3", "1NF Every column holds atomic values and each row is unique."),
    (f"{NF}, slide 5", "2NF No partial dependency of a non-key attribute on part of a composite key."),
    (f"{NF}, slide 7", "3NF No transitive dependency between non-key attributes."),
]

CR = "Crypto Basics.pptx"
CR_OUTLINE = [
    (f"{CR}, slide 1", "Cryptography Basics CS-353 Information Security"),
    (f"{CR}, slide 2", "Symmetric encryption uses one shared key. Examples are DES and AES."),
    (f"{CR}, slide 4", "Asymmetric encryption uses a public and private key pair. RSA is the classic example."),
    (f"{CR}, slide 6", "Hash functions map data to a fixed size digest and cannot be reversed. SHA-256 is common."),
]

CSP = "09 CSP in AI.pptx"
CSP_OUTLINE = [
    (f"{CSP}, slide 1", "Constraint Satisfaction Problems Artificial Intelligence"),
    (f"{CSP}, slide 2", "A CSP has variables, domains and constraints. A solution assigns every variable a value that satisfies all constraints."),
    (f"{CSP}, slide 5", "Sudoku as a CSP Each cell is a variable with domain one to nine and rows, columns and boxes must be all different."),
    (f"{CSP}, slide 9", "Backtracking search assigns one variable at a time and undoes the assignment when a constraint fails."),
]

DATA = [
# ---------- "what is in this file?" with an outline of the whole file ----------
(Q(JD_OUTLINE, "16. Joint Distributions.pptx this file in the downloads can u check it out"),
 f"It's a lecture on joint distributions: the joint pmf first, then marginals (sum over the other variable), conditionals, independence, and covariance at the end [{JD}]. Two random variables at once, because one apparently wasn't enough drama."),

(Q(JD_OUTLINE, "so explain me what is in this slides please"),
 f"It walks through joint pmfs, marginal and conditional distributions, independence and covariance [{JD}]. Start with the joint pmf on slide 2, since everything else is built from that one table."),

(Q(JD_OUTLINE, "summarize this lecture in 2 lines"),
 f"It defines the joint pmf of two discrete variables and shows how to get marginals, conditionals and independence from it, finishing with covariance [{JD}]. Everything comes out of one table."),

(Q(SCH_OUTLINE, "what's in this file"),
 f"It covers four CPU scheduling algorithms: FCFS (and its convoy effect), SJF (best average waiting time but it needs burst times), Round Robin with a time quantum, and priority scheduling, which can starve low-priority processes [{SCH}]. A tour of how the CPU decides who goes next."),

(Q(SCH_OUTLINE, "go through these slides with me"),
 f"Four schedulers, in order: FCFS runs by arrival, SJF picks the shortest job, Round Robin gives everyone a time slice, and priority scheduling runs the most important process first [{SCH}]. Watch out for starvation in that last one."),

(Q(BT_OUTLINE, "summarize the binary trees slides"),
 f"First tree terminology (root, leaf, height), then inorder, preorder and postorder traversals, then binary search trees and their O(h) search, insert and delete [{BT}]. Roots at the top, as nature never intended."),

(Q(BT_OUTLINE, "what does this file cover?"),
 f"Tree vocabulary, the three traversals, and binary search trees, where smaller keys go left and larger go right, with operations costing O(h) [{BT}]. Height is the number to watch."),

(Q(RT_OUTLINE, "check out this pdf"),
 f"It's a routing chapter: distance vector routing (Bellman-Ford, sharing tables with neighbours), link state routing (flooding plus Dijkstra), and the protocols RIP and OSPF that use them [{RT}]. Basically how routers learn the map."),

(Q(NF_OUTLINE, "what is this lecture about"),
 f"Database normalization: 1NF (atomic values), 2NF (no partial dependencies on a composite key) and 3NF (no transitive dependencies) [{NF}]. Three steps toward not storing the same fact ten times."),

(Q(CR_OUTLINE, "give me an overview of this file"),
 f"It introduces symmetric encryption (one shared key, like DES and AES), asymmetric encryption (public and private keys, like RSA), and hash functions such as SHA-256 [{CR}]. Keys, pairs of keys, and one-way fingerprints."),

(Q(CSP_OUTLINE, "what is this lecture about"),
 f"Constraint satisfaction problems: variables, domains and constraints, Sudoku as a worked example, and backtracking search to solve them [{CSP}]. Sudoku, but with academic credibility."),

(Q(CSP_OUTLINE, "explain me what is in these slides"),
 f"A CSP is variables plus domains plus constraints; Sudoku is the running example with each cell as a variable, and backtracking is the solving method that undoes assignments when a constraint fails [{CSP}]. Trial and error, but with rules."),

# ---------- short follow-ups ("explain this slide") with notes from the file in focus ----------
(Q([(f"{JD}, slide 4", "Marginal distributions The marginal pmf of X is found by summing the joint pmf over all values of y."),
    (f"{JD}, slide 5", "Conditional distributions The conditional pmf of X given Y=y is p(x,y) divided by the marginal p_Y(y).")],
   "explain this slide"),
 f"A marginal distribution is what's left when you ignore one variable: add up the joint pmf over every value of y and you get the pmf of X [{JD}, slide 4]. Like summing a table's rows to get the totals."),

(Q([(f"{JD}, slide 6", "Independence X and Y are independent if p(x,y) = p_X(x) p_Y(y) for every pair x, y.")],
   "what does this mean"),
 f"It says knowing Y tells you nothing about X: the joint probability is simply the product of the two marginals, for every single pair [{JD}, slide 6]. One pair that breaks the rule and they're dependent."),

(Q([(f"{BT}, slide 6", "Binary search tree The left subtree holds smaller keys and the right subtree holds larger keys."),
    (f"{BT}, slide 8", "BST operations Search, insert and delete take O(h) time where h is the height of the tree.")],
   "explain it simpler"),
 f"A BST keeps smaller keys on the left and larger on the right, so each comparison lets you skip a whole subtree [{BT}, slide 6]. That's why the operations cost O(h), where h is the height [{BT}, slide 8]."),

(Q([(f"{SCH}, slide 7", "Round Robin Each process gets a fixed time quantum and then goes to the back of the queue.")],
   "can you explain this slide"),
 f"Round Robin gives every process a fixed time slice, and if it isn't finished it goes to the back of the queue [{SCH}, slide 7]. Everyone gets a turn, nobody gets to hog the CPU."),

(Q([(f"{CR}, slide 4", "Asymmetric encryption uses a public and private key pair. RSA is the classic example.")],
   "what does that mean?"),
 f"Instead of one shared key, you get a pair: anyone can use the public key, and only the private key matches it [{CR}, slide 4]. RSA is the classic example. Nice for sending secrets to someone you've never met."),

(Q([(f"{NF}, slide 5", "2NF No partial dependency of a non-key attribute on part of a composite key.")],
   "explain this"),
 f"A table is in 2NF when no non-key column depends on only part of a composite key [{NF}, slide 5]. If a column only needs half the key, it belongs in its own table."),

# ---------- naming the file plus a content question ----------
(Q([(f"{JD}, slide 8", "Covariance Cov(X,Y) = E[XY] - E[X]E[Y] measures how two variables move together.")],
   "what is covariance in 16. Joint Distributions.pptx"),
 f"Cov(X,Y) = E[XY] - E[X]E[Y], and it measures how two variables move together [{JD}, slide 8]. Basically a relationship status for random variables."),

(Q([(f"{SCH}, slide 5", "SJF Shortest Job First minimizes average waiting time but needs to know burst times.")],
   "what does 05 Process Scheduling.pptx say about SJF"),
 f"SJF picks the shortest job first, which minimizes average waiting time, but it needs to know the burst times in advance [{SCH}, slide 5]. Great in theory, hard to predict in practice."),
]

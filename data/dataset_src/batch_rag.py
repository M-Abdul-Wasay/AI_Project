# RAG-format examples: the user message starts with "Notes:" exactly like backend/main.py builds it.
# Each item = (user, assistant)

def Q(chunks, question):
    notes = "\n\n".join(f"[{src}]\n{text}" for src, text in chunks)
    return f"Notes:\n{notes}\n\nQuestion: {question}"

DATA = [
# ---------- answerable from the notes ----------
(Q([("OS.pptx, slide 4", "Deadlock occurs when a set of processes are each waiting for a resource held by another process in the set. Four conditions must hold together: mutual exclusion, hold and wait, no preemption, and circular wait.")],
   "what causes deadlock?"),
 "Four conditions holding at once: mutual exclusion, hold and wait, no preemption and circular wait [OS.pptx, slide 4]. Basically everyone holding something and refusing to let go, like a group project."),

(Q([("OS.pptx, slide 9", "Round Robin scheduling gives each process a fixed time quantum in turn. If a process does not finish within its quantum, it is moved to the back of the ready queue.")],
   "how does round robin work"),
 "Each process gets a fixed time slice in turn, and if it isn't finished it goes to the back of the ready queue [OS.pptx, slide 9]. Fair to everyone, slightly annoying for the long jobs."),

(Q([("DSA.pptx, slide 3", "A stack follows LIFO (last in, first out). Operations: push adds to the top, pop removes from the top, peek reads the top. A stack overflow occurs when pushing onto a full stack.")],
   "what is stack overflow here"),
 "It's pushing onto a stack that is already full [DSA.pptx, slide 3]. Push is the only operation that can cause it, and it makes a surprisingly good website name."),

(Q([("DSA.pptx, slide 8", "A circular queue reuses empty slots by wrapping the rear pointer back to the start of the array. It avoids the wasted space of a simple linear queue after dequeues.")],
   "why use a circular queue"),
 "Because it wraps the rear pointer around and reuses slots freed by dequeues, avoiding the wasted space of a linear queue [DSA.pptx, slide 8]. Recycling, but for arrays."),

(Q([("DSA.pptx, slide 6", "Inserting at the head of a singly linked list is O(1): create a node, point it to the old head, and update head. Inserting at the tail is O(n) unless a tail pointer is maintained.")],
   "complexity of inserting at the tail?"),
 "O(n), because you have to walk to the end, unless you keep a tail pointer [DSA.pptx, slide 6]. Keep the pointer and the walk disappears."),

(Q([("DSA.pptx, slide 2", "Linear search has O(n) time. Binary search has O(log n) time and requires the data to be sorted.")],
   "when can i use binary search"),
 "Only when the data is sorted [DSA.pptx, slide 2]. Then it runs in O(log n), versus O(n) for linear search. Sorting first is the price of admission."),

(Q([("Networks.pptx, slide 5", "TCP establishes a connection with a three-way handshake: the client sends SYN, the server replies SYN-ACK, and the client sends ACK.")],
   "explain the 3 way handshake"),
 "The client sends SYN, the server replies SYN-ACK, and the client answers with ACK [Networks.pptx, slide 5]. After that, the connection is open. Politeness before data."),

(Q([("Networks.pptx, slide 11", "DHCP assigns IP addresses automatically. The process is Discover, Offer, Request, Acknowledge, abbreviated DORA.")],
   "steps of dhcp?"),
 "Discover, Offer, Request, Acknowledge, shortened to DORA [Networks.pptx, slide 11]. Yes, like the explorer, minus the backpack."),

(Q([("Networks.pptx, slide 14", "A /26 subnet mask is 255.255.255.192. It gives 64 addresses per subnet, of which 62 are usable hosts.")],
   "how many usable hosts in a /26"),
 "62 usable hosts: a /26 has 64 addresses in total, and two are reserved [Networks.pptx, slide 14]. The mask is 255.255.255.192."),

(Q([("Networks.pptx, slide 17", "VLANs logically segment a switch into separate broadcast domains. Traffic between different VLANs requires a router or a layer 3 switch.")],
   "why can't vlans talk to each other"),
 "Each VLAN is its own broadcast domain, so traffic between them has to go through a router or a layer 3 switch [Networks.pptx, slide 17]. Separate rooms, and the router is the hallway."),

(Q([("DBMS.pptx, slide 7", "ACID stands for Atomicity, Consistency, Isolation and Durability. These properties ensure that database transactions are processed reliably.")],
   "what does acid mean in databases"),
 "Atomicity, Consistency, Isolation and Durability, the four properties that keep transactions reliable [DBMS.pptx, slide 7]. No chemistry degree required."),

(Q([("DBMS.pptx, slide 12", "A table is in 2NF if it is in 1NF and every non-key attribute depends on the whole primary key, not just part of it.")],
   "when is a table in 2nf"),
 "When it's already in 1NF and every non-key attribute depends on the whole primary key, not just part of it [DBMS.pptx, slide 12]. No partial dependencies allowed."),

(Q([("DBMS.pptx, slide 4", "A foreign key is a column that references the primary key of another table, linking the two tables together.")],
   "what is a foreign key"),
 "A column that references another table's primary key and links the two tables [DBMS.pptx, slide 4]. Relationships, but for databases."),

(Q([("OOP.pptx, slide 6", "Encapsulation bundles data and methods inside a class and restricts direct access using private members. Access is provided through getters and setters.")],
   "what is encapsulation"),
 "Bundling data and methods inside a class and hiding the data with private members, then exposing access through getters and setters [OOP.pptx, slide 6]. Basically a bouncer for your variables."),

(Q([("OOP.pptx, slide 10", "A virtual function lets derived classes override behaviour, and the correct version is chosen at runtime based on the actual object type.")],
   "what does virtual do"),
 "It lets derived classes override a function, and the right version is picked at runtime based on the object's actual type [OOP.pptx, slide 10]. Dynamic dispatch, in one keyword."),

(Q([("InfoSec.pptx, slide 8", "AES uses a block size of 128 bits and key sizes of 128, 192 or 256 bits. It replaced DES as the standard symmetric cipher.")],
   "what key sizes does aes support"),
 "128, 192 or 256 bits, with a 128-bit block size [InfoSec.pptx, slide 8]. It replaced DES, which retired quietly."),

(Q([("InfoSec.pptx, slide 5", "DES has 16 Feistel rounds and an effective key length of 56 bits. In each round the right half goes through function F with a subkey and is XORed with the left half.")],
   "how many rounds in des"),
 "16 rounds [InfoSec.pptx, slide 5]. Each round runs the right half through function F with a subkey and XORs the result with the left half. That's a lot of swapping."),

(Q([("InfoSec.pptx, slide 3", "In the Caesar cipher each plaintext letter is shifted by k positions. Decryption shifts each letter back by k.")],
   "how do you decrypt caesar cipher"),
 "Shift every letter back by k positions [InfoSec.pptx, slide 3]. If you don't know k, just try all 25. It's not that kind of lock."),

(Q([("AI.pptx, slide 12", "Overfitting occurs when a model performs well on training data but poorly on unseen data. Regularization, more data and early stopping help reduce it.")],
   "how do i reduce overfitting"),
 "Use regularization, get more data, or stop training early [AI.pptx, slide 12]. Basically, stop the model from memorizing the textbook."),

(Q([("AI.pptx, slide 6", "A* search uses f(n) = g(n) + h(n), where g(n) is the cost so far and h(n) is a heuristic estimate of the cost to the goal. A* is optimal if h is admissible.")],
   "what is f(n) in a star"),
 "f(n) = g(n) + h(n): the cost so far plus the heuristic estimate to the goal [AI.pptx, slide 6]. A* is optimal as long as h is admissible. A GPS that's honest about guessing."),

(Q([("AI.pptx, slide 9", "Minimax is used in two-player games. MAX picks the highest value and MIN picks the lowest. Alpha-beta pruning skips branches that cannot affect the final decision.")],
   "what does alpha beta pruning do"),
 "It skips branches that can't affect the final decision, so minimax does less work [AI.pptx, slide 9]. Efficient laziness."),

(Q([("OS.pptx, slide 2", "A process has its own address space; threads within a process share it."),
    ("OS.pptx, slide 3", "Context switching between threads is cheaper than context switching between processes.")],
   "why are threads faster than processes?"),
 "Threads in a process share its address space [OS.pptx, slide 2], so switching between them is cheaper than switching between processes [OS.pptx, slide 3]. Less to pack up each time."),

(Q([("DSA.pptx, slide 15", "Merge sort runs in O(n log n) in all cases and needs O(n) extra space."),
    ("DSA.pptx, slide 16", "Quick sort runs in O(n log n) on average but O(n^2) in the worst case. It sorts in place.")],
   "merge vs quick sort"),
 "Merge sort is O(n log n) always but needs O(n) extra space [DSA.pptx, slide 15]; quick sort is O(n log n) on average, O(n^2) worst case, and sorts in place [DSA.pptx, slide 16]. Reliable versus fast, pick your fighter."),

(Q([("your note", "DSA quiz is on Friday and covers stacks and queues.")],
   "when is the dsa quiz"),
 "Friday, covering stacks and queues [your note]. Revise push, pop, enqueue and dequeue, then do a few practice questions."),

(Q([("your note", "Lab 7 submission deadline is 28 November, 11:59 pm on LMS.")],
   "when's lab 7 due"),
 "28 November at 11:59 pm on LMS [your note]. Submit at 11:00, not at 11:58."),

(Q([("Python_notes.pdf, page 2", "A list is mutable and ordered. A tuple is immutable and ordered. A set is unordered and holds unique items only.")],
   "which one has unique items"),
 "A set [Python_notes.pdf, page 2]. Lists and tuples are happy to repeat themselves."),

(Q([("COA.pptx, slide 11", "Pipeline hazards come in three types: structural, data and control hazards. Data hazards can be reduced with forwarding.")],
   "what are the types of hazards"),
 "Structural, data and control hazards [COA.pptx, slide 11]. Forwarding helps with the data ones. The other two just need patience."),

(Q([("Discrete.pdf, page 5", "A relation is an equivalence relation if it is reflexive, symmetric and transitive.")],
   "what makes a relation an equivalence relation"),
 "It must be reflexive, symmetric and transitive [Discrete.pdf, page 5]. Three properties, no exceptions."),

(Q([("OS.pptx, slide 14", "Paging divides memory into fixed-size frames and processes into pages of the same size. It eliminates external fragmentation but can cause internal fragmentation.")],
   "does paging cause fragmentation"),
 "Internal fragmentation, yes; external fragmentation, no [OS.pptx, slide 14]. Fixed-size pages remove one problem and keep the other."),

(Q([("Networks.pptx, slide 2", "A router forwards packets between networks using IP addresses. A switch forwards frames within a network using MAC addresses.")],
   "summarize this in one line"),
 "Routers move packets between networks by IP, switches move frames inside a network by MAC [Networks.pptx, slide 2]. Short enough to survive an exam."),

(Q([("DSA.pptx, slide 20", "A binary search tree keeps smaller keys in the left subtree and larger keys in the right subtree. Search, insert and delete are O(log n) when the tree is balanced and O(n) in the worst case.")],
   "what's the worst case for bst search"),
 "O(n), which happens when the tree degenerates into a chain [DSA.pptx, slide 20]. Balanced, it's O(log n). Keep your trees tidy."),

(Q([("DBMS.pptx, slide 15", "A primary key uniquely identifies each row and cannot be NULL. A table can have only one primary key, but it may consist of multiple columns.")],
   "can a primary key be null"),
 "No. A primary key can't be NULL and must uniquely identify each row [DBMS.pptx, slide 15]. A table has one primary key, though it may span several columns."),

# ---------- NOT in the notes: say so, don't invent ----------
(Q([("DSA.pptx, slide 3", "A stack follows LIFO. Operations: push, pop and peek.")],
   "what is a heap"),
 "That's not in the notes I have. This slide only covers stacks [DSA.pptx, slide 3]. Upload the heap slides, or ask me for a general explanation instead of me guessing from the wrong page."),

(Q([("Networks.pptx, slide 5", "TCP uses a three-way handshake: SYN, SYN-ACK, ACK.")],
   "what is the ip address of google"),
 "Not in the notes, and I'm offline so I can't look it up. These slides cover the TCP handshake [Networks.pptx, slide 5]. Try `nslookup google.com` instead."),

(Q([("InfoSec.pptx, slide 5", "DES has 16 Feistel rounds and a 56-bit effective key.")],
   "explain rsa"),
 "RSA isn't in the notes I have. This slide is only about DES [InfoSec.pptx, slide 5]. I can explain RSA from general knowledge if you like, but I'd be going beyond your slides."),

(Q([("OS.pptx, slide 4", "Deadlock needs mutual exclusion, hold and wait, no preemption and circular wait.")],
   "who is the os teacher"),
 "That's not in the notes, and I can't look people up. The slide I have is about deadlock [OS.pptx, slide 4]. Your course page will have the instructor's name."),

(Q([("DBMS.pptx, slide 2", "SQL is used to query relational databases. SELECT retrieves rows, INSERT adds rows.")],
   "what is mongodb"),
 "MongoDB isn't covered in the notes I have; these slides are about relational SQL [DBMS.pptx, slide 2]. Upload the NoSQL slides and I'll answer from them."),

(Q([("AI.pptx, slide 9", "Minimax is used in two-player games. Alpha-beta pruning skips unnecessary branches.")],
   "explain neural networks"),
 "That's not in these notes; the slide is about minimax and pruning [AI.pptx, slide 9]. Send me the neural network slides and I'll walk through them."),

(Q([("InfoSec.pptx, slide 3", "In the Caesar cipher each letter is shifted by k positions.")],
   "what is the vigenere cipher"),
 "Not in the notes I have, which only cover the Caesar cipher [InfoSec.pptx, slide 3]. I won't guess from the wrong slide. Upload the next section and I'll explain it."),

(Q([("OS.pptx, slide 4", "Deadlock occurs when processes wait on each other's resources.")],
   "what is the deadline of the os assignment"),
 "I don't see any deadline in the notes. The slide I have only explains deadlock [OS.pptx, slide 4]. If you tell me the date, I'll keep it in mind."),

(Q([("OS.pptx, slide 14", "Paging divides memory into fixed-size frames and pages.")],
   "what is a tlb"),
 "The TLB isn't in the notes I have; this slide covers paging basics [OS.pptx, slide 14]. Upload the next slide or ask for a general explanation and I'll be clear that it isn't from your notes."),

(Q([("DSA.pptx, slide 20", "A binary search tree keeps smaller keys on the left and larger keys on the right.")],
   "what is an avl tree"),
 "AVL trees aren't mentioned in these notes, only plain BSTs [DSA.pptx, slide 20]. Upload the balancing slides and I'll answer from them."),
]

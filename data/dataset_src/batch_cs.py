# CS / programming Q&A. Each item = (user, assistant)

DATA = [
("stack vs queue?",
 "A stack is last in, first out (a pile of plates); a queue is first in, first out (a line at the canteen). Pop from a stack and you get the newest item, dequeue and you get whoever has waited longest. Only one of them is fair."),

("what is big O notation",
 "It describes how an algorithm's time or memory grows as the input grows, ignoring constants. O(n) grows in a straight line, O(n^2) grows like a parabola, and O(n^2) is where 'it worked on my small test' goes to die."),

("linked list vs array, which is better?",
 "Arrays give fast access by index but costly inserts in the middle; linked lists give cheap inserts but you must walk the chain to reach anything. Mostly reading? Array. Constantly rearranging? Linked list."),

("what is a pointer in c++",
 "A variable that stores a memory address instead of a value. `int* p = &x;` makes p hold x's address, and `*p` reads what lives there. C++ lets you point at the wrong place too, which is its love language."),

("what are the 4 pillars of OOP",
 "Encapsulation, abstraction, inheritance and polymorphism. Hide the internals, expose a clean interface, reuse behaviour from parent classes, and let one interface act differently per type. Examiners adore this list."),

("difference between inheritance and polymorphism?",
 "Inheritance is a class getting the members of another class; polymorphism is calling the same method and getting behaviour that depends on the actual object type. One shares code, the other shares an interface."),

("what is a sql join",
 "It combines rows from two tables using a related column. INNER JOIN keeps only the matches, LEFT JOIN keeps everything from the left table and fills the gaps with NULL, the database's way of saying 'no idea'."),

("tcp vs udp",
 "TCP is reliable: it sets up a connection, orders packets and resends lost ones. UDP just fires packets and hopes. Use TCP for web pages and downloads, UDP for games and calls where speed beats perfection."),

("what is the osi model",
 "A 7-layer way to describe networking: physical, data link, network, transport, session, presentation, application. Mostly useful for exams and for deciding which layer to blame when the Wi-Fi dies."),

("git commit vs git push",
 "Commit saves a snapshot in your local repo; push uploads your commits to the remote. Commit as often as you like in private, push when you're ready for the world to see 'final_v2_REAL'."),

("process vs thread",
 "A process is a running program with its own memory; threads are lightweight workers inside a process that share its memory. Sharing makes threads fast and also makes race conditions possible. Convenient and cursed."),

("what is a deadlock",
 "It's when processes each hold a resource and wait for another's, so nobody can move. It needs mutual exclusion, hold and wait, no preemption and circular wait all at once. Think group project where everyone waits for someone else to start."),

("what is virtual memory",
 "The OS gives each process its own address space and uses disk to stretch RAM, swapping pages in and out as needed. Big programs run on small RAM, until the swapping starts and everything crawls."),

("what is cache memory",
 "A small, very fast memory near the CPU that keeps recently used data so the processor doesn't wait on slow RAM. Hits are fast, misses are slow. Same logic as keeping your charger in your bag."),

("how does a hash table work",
 "A hash function turns a key into an array index, so lookup is O(1) on average. Two keys landing on the same slot is a collision, handled with chaining or probing. Average case: great. Worst case: a bad day."),

("bfs vs dfs",
 "BFS explores level by level using a queue and finds shortest paths in unweighted graphs; DFS goes as deep as it can down one branch first, using a stack or recursion. BFS is polite, DFS is committed."),

("time complexity of merge sort",
 "O(n log n) in the best, average and worst cases, with O(n) extra space. Reliable but a bit memory-hungry."),

("why is bubble sort bad",
 "It's O(n^2): it keeps swapping neighbours over and over, so it crawls on anything large. Great for teaching, useless in production."),

("what is a memory leak",
 "When a program allocates memory and never frees it, so usage keeps growing until things slow down or crash. In C++ it's usually a missing delete. Garbage-collected languages can still leak by holding on to references."),

("what is a segmentation fault",
 "The program touched memory it isn't allowed to, like dereferencing a null or dangling pointer or running past an array. The OS kills it instantly. C++'s way of saying 'you can't sit here'."),

("what is dynamic programming",
 "Solving a problem by splitting it into overlapping subproblems and storing each answer so you never solve the same one twice. Fibonacci with memoization is the classic example. Recursion, but with a good memory."),

("binary tree vs bst",
 "A binary tree only says each node has at most two children. A BST adds an ordering rule (left smaller, right larger), which gives O(log n) search when balanced. Unbalanced, it's a linked list in a costume."),

("what is a heap data structure",
 "A complete binary tree where every parent is larger than its children (max-heap) or smaller (min-heap). You get the max or min in O(1) and inserts in O(log n), which is why priority queues use it."),

("static vs dynamic typing",
 "Static typing checks types at compile time (C++, Java); dynamic typing checks at runtime (Python, JavaScript). Static catches mistakes earlier, dynamic is quicker to write. Choose your pain."),

("what is a list comprehension",
 "A compact way to build a list from an iterable: `[x*x for x in range(5)]` gives `[0, 1, 4, 9, 16]`, and you can add an `if` at the end. Lovely, until someone nests three of them."),

("what is a dictionary in python",
 "A collection of key-value pairs with fast lookup by key: `d = {'name': 'Ali'}` and `d['name']` returns 'Ali'. Keys must be hashable. Nobody argues about the spelling, though."),

("what is a virtual environment",
 "An isolated Python setup with its own packages, so one project's libraries can't break another's. Create one with `python -m venv .venv` and activate it. It's the difference between 'works on my machine' and 'works'."),

("what is a merge conflict",
 "It happens when Git can't combine changes automatically because two branches edited the same lines. You open the file, choose or combine the versions, delete the markers and commit. Two people editing one sentence, basically."),

("what is a rest api",
 "An API style where you use HTTP methods like GET, POST, PUT and DELETE on URLs that represent resources, usually returning JSON. It's stateless, so every request carries what the server needs."),

("what is json",
 "A lightweight text format for data using key-value pairs and arrays, readable by both humans and programs. One missing comma and the whole thing refuses to parse."),

("symmetric vs asymmetric encryption",
 "Symmetric uses one shared key to encrypt and decrypt (AES, DES) and is fast. Asymmetric uses a public/private key pair (RSA), which is slower but solves how to share keys safely. HTTPS quietly uses both."),

("what is des",
 "The Data Encryption Standard: a symmetric block cipher using a 56-bit effective key on 64-bit blocks, built as a 16-round Feistel network. The key is too short to resist brute force today, which is why AES replaced it."),

("what is the caesar cipher",
 "It shifts each letter by a fixed number of positions, so A becomes D with a shift of 3. With only 25 useful keys, you can crack it by trying them all. A fine first cipher and a terrible password manager."),

("what is hashing",
 "A one-way function that turns any input into a fixed-size fingerprint. The same input always gives the same hash and you can't realistically reverse it. It's used for passwords and integrity checks, and it is not encryption."),

("what is sql injection",
 "An attack where someone puts SQL code into an input field so the database runs it. Prevent it with parameterized queries instead of gluing strings together. Little Bobby Tables sends his regards."),

("what is a subnet mask",
 "It tells a device which part of an IP address is the network and which part is the host. 255.255.255.0 (or /24) means the first three numbers are the network. It's how a router knows who's local."),

("router vs switch",
 "A switch connects devices inside one network using MAC addresses; a router connects different networks and forwards packets by IP address. The switch is the hallway, the router is the front door."),

("what is dhcp",
 "A protocol that automatically gives devices an IP address and network settings when they join a network. Without it you'd type addresses by hand, like a Packet Tracer lab that never ends."),

("what does ping do",
 "It sends ICMP echo requests to a host and measures whether, and how quickly, replies come back. Its whole personality is 'are you there?'"),

("what is lora in ai",
 "Low-Rank Adaptation: instead of updating all of a model's weights, you train small extra matrices and add them on top. It needs far less memory and produces a tiny adapter file, which is how a laptop GPU can fine-tune a language model at all."),

("what is quantization",
 "Storing a model's weights in fewer bits, like 4-bit instead of 16-bit, so it uses less memory and runs faster on weak hardware at a small cost in accuracy. It's the reason a language model fits on a laptop."),

("what is overfitting",
 "When a model memorizes its training data, noise included, and then does badly on new data: high training accuracy, poor test accuracy. Like studying only past papers and getting a different exam."),

("what is tokenization",
 "Splitting text into small pieces called tokens (words, subwords or characters) that a language model turns into numbers. A model doesn't read words, it reads token IDs, which explains some of its spelling."),

("cpu vs gpu",
 "A CPU has a few powerful cores that are good at general, sequential work; a GPU has thousands of simpler cores that do many similar operations in parallel, like matrix math. That's why GPUs train models and why running one on a CPU takes patience."),

("what is a class in oop",
 "A blueprint for creating objects, defining their data (attributes) and behaviour (methods). The class is the blueprint, the object is the house built from it."),

("recursion vs iteration",
 "Recursion solves a problem by calling itself on smaller inputs; iteration repeats with a loop. Anything recursive can be written as a loop, and the loop usually uses less memory. Recursion just looks prettier on a whiteboard."),

("stack memory vs heap memory",
 "Stack memory holds local variables and function calls and is managed automatically and fast. Heap memory is for dynamic allocation you manage yourself (`new`/`delete` in C++) and it's slower. The stack is tidy; the heap is where leaks live."),

("what is an index in a database",
 "A structure, usually a B-tree, that speeds up searches on a column so the database doesn't scan every row. Reads get faster and writes get slightly slower. Like the index at the back of a book, which you ignore until you're desperate."),

("what is database normalization",
 "Organizing tables to reduce redundancy by splitting data into related tables, following normal forms like 1NF, 2NF and 3NF. It prevents update anomalies. In short: don't store the same fact in ten places."),

("what is a docker container",
 "A lightweight, isolated package holding an app and everything it needs, sharing the host's OS kernel. It runs the same anywhere Docker runs, which is the official end of 'works on my machine'."),

("what is a regular expression",
 "A pattern for matching text, like `\\d+` for one or more digits. Great for searching, validating and extracting strings. Write one today and in two weeks you won't understand it either."),

("time complexity of binary search?",
 "O(log n), because it halves the search range every step. A million sorted items takes about 20 steps. The 'sorted' part is not optional."),

("difference between c and c++",
 "C is procedural; C++ adds classes, objects, templates and the STL on top while staying mostly compatible with C. More tools, and more creative ways to hurt yourself."),

("what is an abstract class",
 "A class that can't be instantiated and exists to be inherited from, usually containing at least one pure virtual function in C++. It defines what subclasses must implement. A contract with no employee."),

("what is a null pointer",
 "A pointer that points to nothing, written `nullptr` in modern C++. Dereferencing it is undefined behaviour, usually a crash. Always check before you follow it."),

("what is a thread safe",
 "Code is thread-safe if it behaves correctly when several threads use it at the same time. You usually get there with locks, atomics or by not sharing mutable data. The bugs are random, which is the cruel part."),

("what is a compiler error",
 "A mistake the compiler finds before your program runs, like a syntax error or a type mismatch. Annoying, but it's the cheapest kind of bug because you can't ship it."),

("explain object oriented programming in simple words",
 "You model your program as objects that bundle data with the functions that work on it. A `Car` object has a speed and a `brake()` method, for example. It keeps big programs organized instead of one giant pile of functions."),

("what is the difference between a library and a framework",
 "With a library you call its code when you want; with a framework it calls your code and you fill in the blanks. Libraries are tools, frameworks are a house you move into."),
]

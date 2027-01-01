<HTTP>

HTTP (HyperText Transfer Protocol) is the set of rules clients and servers use to talk on the web. The client (browser, mobile app, script) sends a request, and the server sends back a response.

It is stateless: each request stands alone, and the protocol doesn't remember previous ones. Logins work because the client resends a cookie or token every time.

<Anatomy of a URL>
https://api.shop.com:443/products/42?currency=NPR#reviews
\___/   \__________/ \_/ \_________/ \__________/ \_____/
scheme      host     port    path        query    fragment

The fragment stays in the browser and is never sent to the server.

<Requests and responses>

A request has a method, a path, headers and an optional body:
***
http
POST /products HTTP/1.1
Host: api.shop.com
Content-Type: application/json
Authorization: Bearer eyJhbGci...

{"name": "Hoodie", "price": 2500}
***

A response has a status code, headers and an optional body:
***
http
HTTP/1.1 201 Created
Content-Type: application/json
Location: /products/43

{"id": 43, "name": "Hoodie", "price": 2500}

***
<Methods>

Method	Purpose	                     Safe	 Idempotent
GET	    Read	                      Yes	   Yes
POST	Create or trigger an action	   No	   No
PUT  	Replace entirely	           No	  Yes
PATCH	Update partially	           No	  Not guaranteed
DELETE	Remove	                       No	  Yes

Safe means it isn't meant to change anything. Idempotent means repeating it has the same effect as doing it once. This matters for retries: if the network drops during a POST payment, retrying blindly could charge twice.

Status codes
2xx, success: 200 OK, 201 Created, 204 No Content
3xx, redirection: 301 Moved Permanently, 304 Not Modified
4xx, client's fault: 400 Bad Request, 401 Unauthorized (not authenticated), 403 Forbidden (not allowed), 404 Not Found, 409 Conflict, 422 Unprocessable Content, 429 Too Many Requests
5xx, server's fault: 500 Internal Server Error, 502 Bad Gateway, 503 Service Unavailable

<Important headers>
Content-Type says what format the body is in, and Accept says what the client wants back.
Authorization carries credentials.
Set-Cookie and Cookie let state persist across requests.
Cache-Control and ETag control caching, so unchanged data isn't downloaded again.
Access-Control-Allow-Origin is part of CORS, which controls whether a web page from one origin can read responses from another.


<HTTPS and versions>

HTTPS is HTTP over TLS, which encrypts the traffic and verifies the server's identity.
Like, in Http , body is not secured and encrypted but https encrypts using ssl or tls protocols.
like, there is ssl certificate such that sender encrypts data with its private key and the receiver has his public key and decrypts . most beautiful concept..

HTTP/1.1 is text-based and reuses connections.
HTTP/2 is binary and sends many requests in parallel over one connection.
HTTP/3 runs on QUIC (over UDP), so one lost packet doesn't stall every stream.

Methods, headers and status codes mean the same across all three.



<REST>

REST (Representational State Transfer) is an architectural style, not a protocol, described by Roy Fielding in 2000. You model your system as resources (products, users, orders), give each a URL, and act on them with HTTP methods.

<The six constraints>
Client-server: the UI and data storage are separated.
Stateless: each request carries everything needed to process it.
Cacheable: responses say whether they can be cached.
Uniform interface: resources are addressed and manipulated in a consistent way.
Layered system: proxies and load balancers can sit in between without the client knowing.
Code on demand (optional): the server can send executable code, such as JavaScript.
Designing endpoints

Use nouns in URLs and let the method be the verb:

Action	            Good	        Avoid
List products	GET /products	    GET /getAllProducts
Get one	        GET /products/42	GET /product?action=view&id=42
Create	         POST /products	     POST /createProduct
Delete	        DELETE /products/42	 GET /products/42/delete

<Other common practices:>

Use query strings for filtering and pagination: /products?category=hoodie&page=2&limit=20
Nest only where it helps: /users/7/orders
Version your API: /v1/products
Return a consistent error shape, with the correct status code.

Strict REST also includes HATEOAS, where responses contain links to the next possible actions. Most "REST APIs" skip it.

<A small example (FastAPI)>

***
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

app = FastAPI()
products = {}

class Product(BaseModel):
    name: str
    price: float

@app.post("/products", status_code=201)
def create(product: Product):
    pid = len(products) + 1
    products[pid] = product
    return {"id": pid, **product.model_dump()}

@app.get("/products/{pid}")
def read(pid: int):
    if pid not in products:
        raise HTTPException(404, "Product not found")
    return {"id": pid, **products[pid].model_dump()}


    ***



For api design, i have a seperate repo , and auth,jwt and other stuffs are being implemented in the project.
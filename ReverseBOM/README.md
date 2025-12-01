# reverseBOMtool

Reverse BOM Tool is a full-stack application for working with Bill of Materials (BOM) data from CSV files. It includes a backend API suite and a Vue.js frontend for easy interaction.

- **Backend APIs:** Located in `/server/`
  - **Disassembly BOM CSV API:** `disassemblyApp.py` (runs on port **8000**)
  - **Assembly BOM CSV API:** `ProdApp.py` (runs on port **8002**)
  - **Main Functional API:** `app.py` (runs on port **8001**)
- **Frontend:** Vue.js project in `/client/vue-project/`

```mermaid
flowchart BT
  id6[(Disassembly BOM CSV)] --> id3;
  id5[(Assembly BOM CSV)] --> id4;
  id4[Assembly BOM API] --> id2;
  id3[Disassembly BOM API] --> id2;
  id2[Main Functional API] --> id1[Frontend] ;
```

---

## Installation

1.  **Clone the repository:**

    ```sh
    git clone [https://github.com/rEUman-ReverseBOM/ReverseBOM.git](https://github.com/rEUman-ReverseBOM/ReverseBOM.git)
    cd ReverseBOM
    ```

2.  **Backend Setup**

    - Navigate to the server directory:

      ```sh
      cd server
      ```

    - Create and activate a virtual environment:

      ```sh
      python -m venv env
      # Windows:
      .\env\Scripts\activate
      # macOS/Linux:
      # source env/bin/activate
      ```

    - Install the required Python packages:

      ```sh
      pip install -r requirements.txt
      ```

3.  **Frontend Setup**

    - Open a new terminal and navigate to the Vue project directory:

      ```sh
      cd client/vue-project
      ```

    - Install frontend dependencies:

      ```sh
      npm install
      ```

---

## Usage

1.  **Running the Backend APIs**

From the `/server` directory, start all backend services (use `run_all.py` for correct ports):

```sh
python run_all.py
```

2.  **Running the frontend**

From the `/client/vue-project` directory, start the app:

```sh
npm run dev

```

3.  **Using the Webapp**

    1. Navigate to [http://localhost:5173/](http://localhost:5173/)
    2. Go to **"Product to Core Mapping"** on the navigation bar (top of window).
    3. For each product to query, enter the product number and quantity.  
       _Example entry:_ products (`PN000001`, `PN000105`, `PN000106`) with quantity `10` each.
    4. Select search method toggles:
       - **Direct product to core mapping:**  
         Enabling this limits the Golden BOM for each component to the best configuration from a single core, mimicking traditional remanufacturing methods. If this remains disabled, smart cross-product allocation will be used.
       - **Allow reconditioned conflict:**  
         Enabling this allows reconditioned components to be used in multiple assemblies, increasing the total number used, but also increasing disassemblies required to fulfill this need.
    5. Navigate the results containers to view results.

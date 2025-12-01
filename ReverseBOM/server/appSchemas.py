from pydantic import BaseModel, Field
from typing import Any, List, Optional, Dict
#TODO: Change wording from FG to something more suitable

#Requests
class productRequest(BaseModel):
    finalPartNumber: str = Field(
        ...,
        description="Identifier of the desired finished product",
        examples=["PN000001", "PN000112"] 
    )
    quantity: int = Field(
        ...,
        description="How many of this final product are desired",
        examples=[10]
    )
class BOMRequest(BaseModel):
    finalPartNumber: str
    quantity: int
class selectionBOMRequest(BaseModel):
    singleCoreSelection: bool = Field(
        default=False)
    
    conflictSelection: bool = Field(
        default=True)
    
    MassTarget: bool = Field(
        default=True)
    
    BOMRequest: List[BOMRequest]
class ComponentGroupSearchRequest(BaseModel):
    componentNumbers: List[str] = Field(
        ...,
        description="List of component numbers to search for"
    )

#yield for Core Calculations for component group search
class ComponentYield(BaseModel):
    id: str = Field(
        default=...,
        description="Unique component ID, format: <Finished Product>-<component index> (e.g., CC1234567-1)",
        examples=["CC1234567-1"]
    )
    componentNumber: str = Field(
        default=...,
        description="Component number",
        examples=["KX1234/1FG"]
    )
    partDescription: str = Field(
        default=...,
        description="Description of the component",
        examples=["Spacer"]
    )
    quantity: float = Field(
        default=...,
        description="Regeneration percentage for the component as a negative value",
        examples=[-100]
    )
    yieldQuantity: float = Field(
        default=...,
        description="Calculated yield for the component, formula: input quantity * regeneration percentage / 100",
        examples=[100]
    )

# Class for full BOM component
class BOMComponent(BaseModel):
    id: str = Field(
        ...,
        description="Unique identifier for the component in the BOM, format: <FinalPN>-<index>",
        examples=["PN000001-1"],
    )
    finalPartNumber: str = Field(
        ...,
        description="Final part number (from 'FinalPN' column)",
        examples=["PN000001", "PN000112"],
    )
    level: int = Field(
        ...,
        description="BOM explosion level (Level column)",
        examples=[1, 2, 3, 4, 5],
    )
    componentNumber: str = Field(
        ...,
        description="Component Part Number",
        examples=["CN000003", "CN001045"],
    )
    objectDescription: str = Field(
        ...,
        description="Description of the component",
        examples=["NAME000001", "NAME000002"],
    )
    componentQuantity: float = Field(
        ...,
        description="Component quantity",
        examples=[1, 2, 0.7],
    )
    componentUnit: str = Field(
        ...,
        description="Unit of the component",
        examples=["PC", "KG", "G"],
    )
    phantomItem: bool = Field(
        ...,
        description="Phantom item (boolean)",
        examples=[True, False],
    )
    bulkMatItemMat: Optional[str] = Field(
        None,
        description="Bulk Material (Item Material) Unsure if this is bool or not",
        examples=["", "x"],
    )
    assemblyIndicator: bool = Field(
        ...,
        description="Assembly indicator (boolean, True if component has children)",
        examples=[True, False],
    )
    netWeight: Optional[float] = Field(
        None,
        description="Net Weight - only for end components not assemblies",
        examples=[0.12, 11.279],
    )
    weightUnit: Optional[str] = Field(
        None,
        description="Weight Unit",
        examples=["KG", "G"],
    )
    priority: Optional[str] = Field(
        None,
        description="Priority for assembly selection",
        examples=["0", "1", "2"],
    )
    alternativeItem: bool = Field(
        ...,
        description="Alternative item (boolean, True if 'X', else False)",
        examples=[True, False],
    )
    usageProbability: Optional[str] = Field(
        None,
        description="Usage probability for priority selection",
        examples=["30", "99", "1"],
    )
    altItemGroup: Optional[str] = Field(
        None,
        description="Alternative Item Group",
        examples=["", "1"],
    )
    materialType: Optional[str] = Field(
        None,
        description="type of material for component",
        examples=["Steel", "Polymer"],
    )
    isReman: bool = Field(
        ...,
        description="Component is a reconditioned Component (boolean, True if 'X', else False)",
        examples=[True, False],
    )
    components: List["BOMComponent"] = Field(
        default_factory=list,
        description="Child components (sub-assemblies) of this component",
    )

class BOMTree(BaseModel):
    finalPartNumber: str = Field(
        ...,
        description="The final part number for this BOM tree",
        examples=["PN000001", "PN000112"],
    )
    components: List[BOMComponent] = Field(
        ...,
        description="Top-level components for this final part number", 
    )

# Class for Core BOM
class coreComponent(BaseModel):
    id: str = Field(
        default=...,
        description="Unique identifier for the component in the BOM, format: <Finished Product>-<order number> (e.g., CC1186551-001)",
        examples=["CORE000001-3"],
    )
    componentNumber: str = Field(
        default=...,
        description="Component Part Number (Material Plant View column)",
        examples=["CN000001", "CN000112"],
    )
    partDescription: str = Field(
        default=...,
        description="Description of the component (Material description column)",
        examples=["NAME000001", "NAME000002"],
    )
    quantityNoDim: Optional[float] = Field(
        default=None,
        description="this corresponds to -100x the component yield rate(Quantity w/o Dim column, may be negative)",
        examples=[-70],
    )
    netWeight: Optional[float] = Field(
        default=None,
        description="this corresponds to weight of the component in kg",
        examples=[0.1],
    )
    materialType: Optional[str] = Field(
        None,
        description="type of material for component",
        examples=["Steel", "Polymer"],
    )

class CoreBOM(BaseModel):
    finishedProduct: str = Field(
        default=...,
        description="Identifier of the Core (Finished Product column)",
        examples=["CORE000007"],
    )
    components: List[coreComponent] = Field(
        default=...,
        description="List of all components making up the BOM for this finished product / Core",
    )

# Response from optimal core selection and sourcing algorithm
class ComponentYieldDetail(BaseModel):
    componentNumber: str
    yieldPerCore: float
    totalYield: int

class CoreRequirement(BaseModel):
    coreNumber: str
    quantityToDisassemble: int
    componentYields: List[ComponentYieldDetail]

class FinalRequiredComponent(BaseModel):
    componentNumber: str
    required: float
    produced: int

class FinalLeftoverComponent(BaseModel):
    componentNumber: str
    quantity: int
    totalNetWeight: float
    materialType: Optional[str]

class OptimalSourcingResponse(BaseModel):
    coreRequirements: List[CoreRequirement]
    finalRequiredComponents: List[FinalRequiredComponent]
    finalLeftoverComponents: List[FinalLeftoverComponent]
    
# Represents the final 'Golden BOM' for a product, including all components and their quantities
class OptimalBOM(BaseModel):
    finalPartNumber: str
    components: List[BOMComponent]
    fgCount: float
    totalFGCount: float

class FGAssignmentDetail(BaseModel):
    containedIn: List[str]
    assignedTo: List[str]
    Qty: float

class FGAssignment(BaseModel):
    """Represents the complete assignment data for a single component."""
    componentNumber: str = Field(..., description="The component part number being assigned.")
    assignmentDetails: FGAssignmentDetail

class FGRequirement(BaseModel):
    componentNumber: str
    Qty: float

class FGPartsPerBOM(BaseModel):
    productNumber: str = Field(
        ...,
        description="The final product number."
    )
    parts: List[str] = Field(
        ...,
        description="A list of all possible remanufactured parts this product could contain."
    )

class OptimalBOMResponse(BaseModel):
    fgPartsPerBom: List[FGPartsPerBOM] = Field(
        default=...,
        description="A list detailing all possible remanufactured parts for each product.",
    )
    commonFgParts: List[str] = Field(
        default=...,
        description="A list of remanufactured parts that are common to more than one requested product."
    )
    fgAssignments: List[FGAssignment] = Field(
        ...,
        description="A list containing the optimal assignment of each common remanufactured part."
    )
    fgRequirements: Dict[str, List[FGRequirement]] = Field(
        default=...,
        description="The total required quantity of each remanufactured part for each final product, based on the optimal BOM."
    )
    optimalBoms: List[OptimalBOM] = Field(
        default=...,
        description="A list containing the final 'Golden BOM' for each requested product."
    )


class CoreMatchingEntry(BaseModel):
    finalPartNumber: str
    finishedProduct: str
class OptimalSourcingWithBOMResponse(BaseModel):
    optimalBOMResponse: OptimalBOMResponse
    optimalSourcingResponse: OptimalSourcingResponse 
    coreMatching: Optional[List[CoreMatchingEntry]] = None
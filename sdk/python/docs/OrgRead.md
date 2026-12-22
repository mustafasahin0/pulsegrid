# OrgRead


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**announcement_banner** | **str** |  | [optional] 
**brand_color** | **str** |  | [optional] 
**created_at** | **datetime** |  | 
**id** | **int** |  | 
**logo_url** | **str** |  | [optional] 
**max_monitors** | **int** |  | 
**name** | **str** |  | 
**plan** | **str** |  | 
**slug** | **str** |  | 

## Example

```python
from pulsegrid_sdk.models.org_read import OrgRead

# TODO update the JSON string below
json = "{}"
# create an instance of OrgRead from a JSON string
org_read_instance = OrgRead.from_json(json)
# print the JSON string representation of the object
print(OrgRead.to_json())

# convert the object into a dict
org_read_dict = org_read_instance.to_dict()
# create an instance of OrgRead from a dict
org_read_from_dict = OrgRead.from_dict(org_read_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)



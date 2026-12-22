# CertificateRead


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**created_at** | **datetime** |  | 
**expires_at** | **datetime** |  | 
**hostname** | **str** |  | 
**id** | **int** |  | 
**issuer** | **str** |  | 
**last_checked_at** | **datetime** |  | 
**org_id** | **int** |  | 
**port** | **int** |  | 
**status** | **str** |  | 
**subject** | **str** |  | 
**warn_days_before** | **int** |  | 

## Example

```python
from pulsegrid_sdk.models.certificate_read import CertificateRead

# TODO update the JSON string below
json = "{}"
# create an instance of CertificateRead from a JSON string
certificate_read_instance = CertificateRead.from_json(json)
# print the JSON string representation of the object
print(CertificateRead.to_json())

# convert the object into a dict
certificate_read_dict = certificate_read_instance.to_dict()
# create an instance of CertificateRead from a dict
certificate_read_from_dict = CertificateRead.from_dict(certificate_read_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


